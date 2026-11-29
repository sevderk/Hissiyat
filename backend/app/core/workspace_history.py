"""Bounded owner history for reopenable public pageview and local Explore results."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
import re

from sqlalchemy import MetaData, delete, select, text

from app.core.schema import workspace_saved_runs

HISTORY_HEADER = "X-Hissiyat-History-Owner"
KEEP_DAYS = 30
KEEP_RUNS = 20
MAX_SNAPSHOT_BYTES = 1024 * 1024
FORMAT = 1
KINDS = {
    "wiki_pageviews": {"wiki_pageviews", "wiki_comparison"},
    "explore": {"explore"},
    "wiki_explore": {"wiki_explore"},
    "trends": {"trends"},
    "wiki_trends": {"wiki_trends"},
    "discourse": {"discourse"},
}
table = workspace_saved_runs.to_metadata(MetaData(), schema="public")


class HistoryError(ValueError):
    pass


def owner_hash(value):
    return sha256(value.encode("ascii")).hexdigest() if re.fullmatch(r"[a-f0-9]{64}", value) else None


def _sanitized_result_for_history(run):
    result = run["result"]
    if run["source"] != "discourse":
        return result
    # Strict privacy boundary: NEVER persist raw third-party post excerpts to PostgreSQL.
    # Store only anonymized aggregate metrics, 4-dimension Hissiyat counts, themes, and caveats.
    data = result.get("data") or {}
    safe_data = {key: value for key, value in data.items() if key not in ("excerpts", "editorial_excerpts")}
    safe_data["excerpts"] = []
    safe_data["editorial_excerpts"] = []
    safe_data["excerpts_stripped_on_save"] = True
    return {**result, "data": safe_data}


def snapshot(run):
    if (run["status"] != "completed" or run.get("fictional") or
            run.get("result", {}).get("kind") not in KINDS.get(run["source"], ())):
        raise HistoryError("history_ineligible")
    # These values come from normalized results built by the supported adapters,
    # never client-submitted snapshots, CSV bytes, raw third-party posts, or model output.
    fields = ("id", "draft_id", "version", "source", "scope", "created_at", "status", "result", "evidence", "analysis")
    stored_run = {key: run[key] for key in fields if key in run}
    stored_run["result"] = _sanitized_result_for_history(run)
    data = {"format": FORMAT, "run": stored_run}
    if len(json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")) > MAX_SNAPSHOT_BYTES:
        raise HistoryError("history_size")
    return data


def unpack(row):
    if row.snapshot["format"] != FORMAT:
        raise HistoryError("history_version")
    return {**row.snapshot["run"], "saved_at": row.saved_at.isoformat(), "expires_at": row.expires_at.isoformat()}


def history(database, owner, operation, run_id=None, run=None):
    if database is None:
        raise HistoryError("history_unavailable")
    now = datetime.now(UTC)
    data = snapshot(run) if operation == "save" else None
    owned = table.c.owner_hash == owner
    selected = select(table).where(owned, table.c.expires_at > now)
    exact = selected.where(table.c.run_id == run_id)
    with database.connection() as connection, connection.begin():
        # Reads hide expired records even before physical pruning. Mutating
        # operations prune and serialize saves/deletes for this browser owner.
        if operation == "list":
            return [unpack(row) for row in connection.execute(selected.order_by(table.c.saved_at.desc()).limit(KEEP_RUNS))]
        if operation == "read":
            row = connection.execute(exact).one_or_none()
            return unpack(row) if row else None
        lock = int.from_bytes(bytes.fromhex(owner[:16]), "big", signed=True)
        connection.execute(text("SELECT pg_catalog.pg_advisory_xact_lock(:lock)"), {"lock": lock})
        connection.execute(delete(table).where(table.c.expires_at <= now))
        if operation == "delete":
            return connection.execute(delete(table).where(owned, table.c.run_id == run_id)).rowcount == 1
        previous = connection.execute(exact).one_or_none()
        if previous is not None:
            return unpack(previous)
        if len(connection.execute(select(table.c.run_id).where(owned).limit(KEEP_RUNS)).all()) >= KEEP_RUNS:
            raise HistoryError("history_limit")
        row = connection.execute(table.insert().values(owner_hash=owner, run_id=run_id, saved_at=now,
                                 expires_at=now + timedelta(days=KEEP_DAYS), snapshot=data).returning(table)).one()
        return unpack(row)
