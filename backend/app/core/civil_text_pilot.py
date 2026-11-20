"""Build the B4B historical corpus in memory from one pinned Jigsaw artifact."""

from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
from datetime import UTC, datetime
import gzip
from hashlib import sha256
import heapq
import io
from unicodedata import normalize as unicode_normalize

from app.core import civil_comments as source
from app.core.text_study import MAX_FILE, MAX_TEXT, RISK, SECRET, WORD, normalize

SEED = 20261120
SAMPLE_LIMIT = 360
BUFFER_LIMIT = SAMPLE_LIMIT * 8
ARTICLE_LIMIT = 2
PUBLICATION_LIMIT = 36
VERSION = "civil_text_pilot_v1"
ADDITIONAL_LABELS = ("insult", "identity_attack")
REQUIRED = source.REQUIRED | frozenset(ADDITIONAL_LABELS)
COUNTERS = ("invalid_scope", "length", "privacy_or_markup", "language", "moderation",
            "safety_labels", "exact_duplicate")


@dataclass(frozen=True)
class CivilTextPilot:
    data: bytes
    provenance: dict


def near_duplicate(words, previous):
    if words == previous:
        return True
    if min(len(words), len(previous)) < 12 or min(len(words), len(previous)) * 10 < max(len(words), len(previous)) * 9:
        return False
    a, b = set(zip(words, words[1:], words[2:])), set(zip(previous, previous[1:], previous[2:]))
    return len(a & b) * 10 >= len(a | b) * 9


def eligibility(row):
    from unicodedata import category

    timestamp = source.source_time(row["created_date"])
    if (timestamp is None or not 2015 <= timestamp.year <= 2017
            or not all(source.IDENTIFIER.fullmatch(row[key]) for key in ("id", "article_id", "publication_id"))):
        return "invalid_scope", None, None
    text = " ".join(unicode_normalize("NFKC", row["comment_text"]).split())
    canonical = normalize(text, "en")
    if len(text) > MAX_TEXT or len(WORD.findall(canonical)) < 3:
        return "length", None, None
    if (RISK.search(canonical) or SECRET.search(text) or any(
            category(char) in {"Cc", "Cf"} and char not in "\t\r\n" for char in row["comment_text"])):
        return "privacy_or_markup", None, None
    reason = source.exclusion_reason(text, canonical, row, max_text_chars=MAX_TEXT)
    try:
        if reason is None and any(float(row[label]) != 0 for label in ADDITIONAL_LABELS):
            reason = "safety_labels"
    except (TypeError, ValueError):
        reason = "safety_labels"
    return reason, timestamp, text


def sample_rows(rows, *, expected=source.ARCHIVE_ROWS):
    """Hash-rank eligible rows, then apply conservative diversity limits."""
    counts = dict.fromkeys(COUNTERS, 0)
    fingerprints, ids, candidates = set(), set(), []
    examined = 0
    for row in rows:
        examined += 1
        if examined > expected or None in row or any(row.get(key) is None for key in REQUIRED):
            raise ValueError("civil_pilot_structure")
        reason, timestamp, text = eligibility(row)
        if reason:
            counts[reason] += 1
            continue
        fingerprint = sha256(text.casefold().encode()).digest()
        identifier = sha256(row["id"].encode("ascii")).digest()
        if fingerprint in fingerprints or identifier in ids:
            counts["exact_duplicate"] += 1
            continue
        fingerprints.add(fingerprint)
        ids.add(identifier)
        rank = int.from_bytes(sha256(str(SEED).encode("ascii") + identifier).digest(), "big")
        entry = (-rank, identifier, timestamp.date().isoformat(), row["article_id"], row["publication_id"], text)
        if len(candidates) < BUFFER_LIMIT:
            heapq.heappush(candidates, entry)
        elif entry > candidates[0]:
            heapq.heapreplace(candidates, entry)
    if examined != expected:
        raise ValueError("civil_pilot_structure")
    selected, accepted_words = [], []
    articles, publications, years = Counter(), Counter(), Counter()
    year_publications = defaultdict(Counter)
    diversity = near = 0
    for _, _, day, article, publication, text in sorted(candidates, reverse=True):
        if len(selected) == SAMPLE_LIMIT:
            break
        if articles[article] >= ARTICLE_LIMIT or publications[publication] >= PUBLICATION_LIMIT:
            diversity += 1
            continue
        words = tuple(WORD.findall(text.casefold()))
        if any(near_duplicate(words, previous) for previous in accepted_words):
            near += 1
            continue
        articles[article] += 1
        publications[publication] += 1
        years[day[:4]] += 1
        year_publications[day[:4]][publication] += 1
        selected.append((text, day))
        accepted_words.append(words)
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(("text", "language", "kind", "date"))
    writer.writerows((text, "en", "comment", day) for text, day in selected)
    data = output.getvalue().encode("utf-8")
    if not selected or len(data) > MAX_FILE:
        raise ValueError("civil_pilot_insufficient")
    earlier, later = year_publications["2016"], year_publications["2017"]
    distance = None
    if earlier and later:
        distance = round(sum(abs(earlier[key] / years["2016"] - later[key] / years["2017"])
                             for key in earlier.keys() | later.keys()) / 2, 4)
    return CivilTextPilot(data, {
        "version": VERSION, "upstream": source.SOURCE, "license": source.LICENSE,
        "artifact": source.ARTIFACT, "revision": source.REVISION, "archive_sha256": source.SHA256,
        "sample_sha256": sha256(data).hexdigest(), "seed": SEED,
        "examined": examined, "eligible": len(fingerprints), "excluded": counts,
        "buffered": len(candidates), "sample_limit": SAMPLE_LIMIT, "selected": len(selected),
        "near_duplicate_skips": near, "diversity_skips": diversity,
        "articles": len(articles), "publications": len(publications), "selected_by_year": dict(sorted(years.items())),
        "publication_limit": PUBLICATION_LIMIT, "article_limit": ARTICLE_LIMIT,
        "year_publications": {key: len(counts) for key, counts in sorted(year_publications.items()) if counts},
        "publication_mix_tv_2016_2017": distance,
        "first": min(day for _, day in selected), "last": max(day for _, day in selected),
    })


def prepare_civil_text_pilot(archive):
    if len(archive) != source.ARCHIVE_BYTES or sha256(archive).hexdigest() != source.SHA256:
        raise ValueError("civil_pilot_archive_mismatch")
    with gzip.GzipFile(fileobj=io.BytesIO(archive)) as stream, io.TextIOWrapper(stream, encoding="utf-8-sig", newline="") as text:
        reader = csv.DictReader(text, strict=True)
        fields = reader.fieldnames or []
        if len(set(fields)) != len(fields) or not REQUIRED <= set(fields):
            raise ValueError("civil_pilot_structure")
        sample = sample_rows(reader)
    return CivilTextPilot(sample.data, {**sample.provenance, "retrieved_at": datetime.now(UTC).isoformat()})
