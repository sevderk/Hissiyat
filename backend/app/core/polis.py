"""Bounded joins for the Polis participant matrix export. No network access."""

from collections import Counter
import csv
from datetime import UTC, date, datetime
from hashlib import sha1
from io import StringIO
from pathlib import Path
import re

from app.core.research import ResearchError

REVISION = "3be5785c3f5975d31f4578ee8bbf4426d45b7bf2"
SOURCE = f"https://github.com/compdemocracy/openData/tree/{REVISION}/scoop-hivemind.biodiversity"
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
FILES = {
    "comments.csv": (52444, "09f8d0fed073c8957e05a3be43a9ef657d39dec5"),
    "participants-votes.csv": (213160, "b6345c91a8a8418617f98211492ef307aa090296"),
}
# The published facilitator report includes these pest-control statements.
REVIEWED_IDS = frozenset({"91", "92"})
VOTE = {"1": "agree", "-1": "disagree", "0": "pass"}
MAX_STATEMENTS = 25
MIN_RESPONSES = 5
ID = re.compile(r"(?:0|[1-9][0-9]{0,8})")
PRIVATE = re.compile(r"https?://|www\.|@|[<>]|[\u202a-\u202e\u2066-\u2069]|\b[0-9][0-9 ().+-]{6,}[0-9]\b", re.I)
UNSAFE = re.compile(r"\b(?:ignore all|system prompt|suicide|rape|doxx|kill\s+(?:you|them)|porn)\b", re.I)

FIXTURE_COMMENTS = """timestamp,datetime,comment-id,author-id,agrees,disagrees,moderated,comment-body
1566000000000,2019-08-17T02:40:00Z,1,850001,4,2,1,Public gardens should offer more space for pollinators.
1566000000000,2019-08-17T02:40:00Z,2,850002,2,3,1,Public gardens should publish a seasonal maintenance calendar.
1566000000000,2019-08-17T02:40:00Z,3,850003,0,0,-1,Public gardens should omit this fictional statement.
"""
FIXTURE_VOTES = """participant,group-id,comments,votes,agrees,disagrees,1,2,3
850001,0,1,2,1,1,1,-1,
850002,1,1,2,1,1,-1,1,
850003,0,1,2,1,0,1,0,
850004,1,0,2,0,2,-1,-1,
850005,0,0,2,1,1,1,-1,
850006,1,0,2,1,0,0,1,
850007,0,0,1,1,0,1,,
"""


class ExportError(ValueError):
    pass


def read_export(directory: Path) -> tuple[str, str]:
    if not directory.is_absolute() or str(directory).startswith(("//", "\\\\")):
        raise ExportError("The export requires a local absolute directory.")
    directory = directory.resolve(strict=True)
    if directory.is_relative_to(Path(__file__).resolve().parents[3]):
        raise ExportError("Store the export outside the repository.")
    result = []
    for name, (size, expected) in FILES.items():
        file = directory / name
        if file.resolve(strict=True).parent != directory or not file.is_file():
            raise ExportError("Unexpected export file.")
        with file.open("rb") as stream:
            data = stream.read(size + 1)
        # Match the exact bytes of the published Git blob, including its size.
        if len(data) != size or sha1(f"blob {size}\0".encode() + data).hexdigest() != expected:
            raise ExportError("Unexpected published export bytes.")
        result.append(data.decode("utf-8-sig", errors="strict"))
    return result[0], result[1]


def rows(text: str, required: set[str], limit: int):
    reader = csv.reader(StringIO(text, newline=""), strict=True)
    header = next(reader, [])
    if not required.issubset(header) or len(set(header)) != len(header) or len(header) > 600:
        raise ExportError("Unsupported export header.")
    records = []
    for row in reader:
        if len(row) != len(header) or len(records) >= limit:
            raise ExportError("Invalid export shape or size.")
        records.append(dict(zip(header, row, strict=True)))
    return header, records


def evaluate_export(comments: str, votes: str, start: date, end: date, query: str, *, fictional: bool) -> dict:
    _, statements = rows(comments, {"comment-id", "comment-body", "timestamp", "moderated", "agrees", "disagrees"}, 500)
    header, voters = rows(votes, {"participant"}, 1500)
    ids = [row["comment-id"] for row in statements]
    participants = [row["participant"] for row in voters]
    if (any(not ID.fullmatch(value) for value in (*ids, *participants)) or
            len(set(ids)) != len(ids) or len(set(participants)) != len(participants) or
            not {field for field in header if ID.fullmatch(field)}.issubset(ids)):
        raise ExportError("Ambiguous export identifiers.")

    eligible = []
    for row in statements:
        if not fictional and row["comment-id"] not in REVIEWED_IDS:
            continue
        millis = row["timestamp"]
        stamp = datetime.fromtimestamp(int(millis) / 1000, UTC) if re.fullmatch(r"1[0-9]{12}", millis) else None
        body = row["comment-body"].strip()
        if (row["moderated"] == "1" and stamp and start <= stamp.date() <= end and
                len(body) <= 600 and re.search(r"(?<!\w)" + re.escape(query) + r"(?!\w)", body, re.I) and
                not PRIVATE.search(body) and not UNSAFE.search(body)):
            eligible.append((row, stamp, body))

    selected = []
    counted_participants = set()
    for row, stamp, body in sorted(eligible, key=lambda item: int(item[0]["comment-id"]))[:MAX_STATEMENTS]:
        statement = row["comment-id"]
        cells = [(voter["participant"], voter.get(statement, "")) for voter in voters]
        tally = Counter(VOTE[value] for _, value in cells if value in VOTE)
        responses = tally.total()
        # Blank means no response. A missing column or unknown code is not a pass.
        verified = (statement in header and all(value == "" or value in VOTE for _, value in cells) and
                    row["agrees"] == str(tally["agree"]) and row["disagrees"] == str(tally["disagree"]))
        counts = None
        if verified and responses >= MIN_RESPONSES:
            counts = {"agree": tally["agree"], "disagree": tally["disagree"], "pass": tally["pass"], "responses": responses}
            counted_participants.update(pid for pid, value in cells if value in VOTE)
        selected.append({"id": int(statement), "published_at": stamp.isoformat(),
                         "text": body, "counts": counts,
                         "vote_status": "verified" if counts else "small_sample" if verified else "unverified"})

    return {"examined": len(statements), "eligible": len(eligible), "selected": selected,
            "respondents": len(counted_participants), "geography": "UNKNOWN", "fictional": fictional,
            "source": None if fictional else SOURCE, "revision": None if fictional else REVISION,
            "license": None if fictional else LICENSE}


def run_polis(scope, directory: Path | None) -> dict:
    fictional = scope.source == "polis_fixture"
    if not fictional and directory is None:
        raise ResearchError("approval_required", 403)
    try:
        comments, votes = (FIXTURE_COMMENTS, FIXTURE_VOTES) if fictional else read_export(directory)
        dataset = evaluate_export(comments, votes, scope.start_date, scope.end_date, scope.query, fictional=fictional)
    except (ExportError, OSError, UnicodeError, csv.Error):
        raise ResearchError("invalid_response", 502) from None
    return {"scope": scope.model_dump(mode="json"), "polis_document": dataset}
