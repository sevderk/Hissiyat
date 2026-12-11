"""Bounded owner history for reopenable research results, metadata annotations, and filtering."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
import re
import unicodedata

from sqlalchemy import MetaData, delete, select, text, update

from app.core.run_signals import ensure_series_signals
from app.core.schema import workspace_saved_runs

HISTORY_HEADER = "X-Hissiyat-History-Owner"
KEEP_DAYS = 30
KEEP_RUNS = 20
MAX_SNAPSHOT_BYTES = 1024 * 1024
FORMAT = 1
MAX_CUSTOM_TITLE = 160
MAX_NOTE_LENGTH = 1000
MAX_TAGS = 10
MAX_TAG_LENGTH = 32
KINDS = {
    "wiki_pageviews": {"wiki_pageviews", "wiki_comparison"},
    "explore": {"explore"},
    "wiki_explore": {"wiki_explore"},
    "trends": {"trends"},
    "wiki_trends": {"wiki_trends"},
    "discourse": {"discourse"},
    "unified_360": {"unified_360"},
    "text_lab": {"text_lab"},
    "compare_live": {"compare_live"},
}
KIND_ALIASES = {
    "all": None,
    "360": {"unified_360"},
    "unified_360": {"unified_360"},
    "compare_live": {"compare_live"},
    "compare": {"compare_live"},
    "trends": {"trends"},
    "wiki": {"wiki_pageviews"},
    "wiki_pageviews": {"wiki_pageviews"},
    "wiki_trends": {"wiki_trends"},
    "wiki_explore": {"wiki_explore"},
    "explore": {"explore"},
    "explore_csv": {"explore"},
    "discourse": {"discourse"},
    "text_lab": {"text_lab"},
    "text": {"text_lab"},
}
table = workspace_saved_runs.to_metadata(MetaData(), schema="public")


class HistoryError(ValueError):
    pass


def owner_hash(value):
    return sha256(value.encode("ascii")).hexdigest() if re.fullmatch(r"[a-f0-9]{64}", value) else None


def default_meta() -> dict:
    return {"custom_title": None, "note": None, "tags": [], "pinned": False}


def _clean_optional_text(value, max_length: int) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise HistoryError("invalid_meta")
    cleaned = unicodedata.normalize("NFC", value).strip()
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", cleaned)
    if not cleaned:
        return None
    if len(cleaned) > max_length:
        raise HistoryError("invalid_meta")
    return cleaned


def _clean_tags(value) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise HistoryError("invalid_meta")
    tags: list[str] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, str):
            raise HistoryError("invalid_meta")
        cleaned = " ".join(unicodedata.normalize("NFC", item).split())
        cleaned = re.sub(r"[\x00-\x1f\x7f]", "", cleaned)
        if not cleaned:
            continue
        if len(cleaned) > MAX_TAG_LENGTH:
            raise HistoryError("invalid_meta")
        key = cleaned.casefold()
        if key not in seen:
            seen.add(key)
            tags.append(cleaned)
        if len(tags) > MAX_TAGS:
            raise HistoryError("invalid_meta")
    return tags


def normalize_meta(raw) -> dict:
    if not isinstance(raw, dict):
        return default_meta()
    try:
        custom_title = _clean_optional_text(raw.get("custom_title"), MAX_CUSTOM_TITLE)
        note = _clean_optional_text(raw.get("note"), MAX_NOTE_LENGTH)
        tags = _clean_tags(raw.get("tags"))
        pinned = bool(raw.get("pinned", False))
        return {"custom_title": custom_title, "note": note, "tags": tags, "pinned": pinned}
    except HistoryError:
        return default_meta()


def _strip_discourse_excerpts(discourse_data: dict) -> dict:
    # Strict privacy boundary: NEVER persist raw third-party post excerpts to PostgreSQL.
    # Store only anonymized aggregate metrics, 4-dimension Hissiyat counts, themes, and caveats.
    safe_data = {key: value for key, value in discourse_data.items() if key not in ("excerpts", "editorial_excerpts")}
    safe_data["excerpts"] = []
    safe_data["editorial_excerpts"] = []
    safe_data["excerpts_stripped_on_save"] = True
    return safe_data


def _strip_text_lab_segments(lab_data: dict) -> dict:
    # Strict privacy boundary: NEVER persist raw uploaded documents, paragraphs, or rows to PostgreSQL.
    safe_data = {
        key: value for key, value in lab_data.items()
        if key not in ("segments", "excerpts", "editorial_excerpts", "raw_text", "text", "file_base64")
    }
    safe_data["segments"] = []
    safe_data["excerpts_stripped_on_save"] = True
    return safe_data


def _strip_compare_live_excerpts(compare_data: dict) -> dict:
    # Strict privacy boundary: NEVER persist raw third-party excerpts from ANY compared topic (A..D).
    safe = {k: v for k, v in compare_data.items() if k != "_child_studies"}
    for side_key in ("side_a", "side_b"):
        side = safe.get(side_key)
        if isinstance(side, dict):
            disc = side.get("discourse")
            if isinstance(disc, dict):
                safe[side_key] = {**side, "discourse": _strip_discourse_excerpts(disc)}
    raw_sides = safe.get("sides")
    if isinstance(raw_sides, list):
        cleaned_sides = []
        for entry in raw_sides:
            if isinstance(entry, dict):
                cleaned_entry = {k: v for k, v in entry.items() if k not in ("excerpts", "editorial_excerpts")}
                cleaned_entry["excerpts"] = []
                cleaned_entry["excerpts_stripped_on_save"] = True
                cleaned_sides.append(cleaned_entry)
            else:
                cleaned_sides.append(entry)
        safe["sides"] = cleaned_sides
    safe["excerpts_stripped_on_save"] = True
    return safe


def _sanitized_result_for_history(run):
    result = run["result"]
    source = run["source"]
    if source == "discourse":
        data = result.get("data") or {}
        return {**result, "data": _strip_discourse_excerpts(data)}
    if source == "unified_360":
        data = result.get("data") or {}
        discourse = data.get("discourse")
        if isinstance(discourse, dict):
            return {**result, "data": {**data, "discourse": _strip_discourse_excerpts(discourse)}}
    if source == "compare_live":
        data = result.get("data") or {}
        return {**result, "data": _strip_compare_live_excerpts(data)}
    if source == "text_lab":
        data = result.get("data") or {}
        return {**result, "data": _strip_text_lab_segments(data)}
    return result


def snapshot(run, meta=None):
    if (run["status"] != "completed" or run.get("fictional") or
            run.get("result", {}).get("kind") not in KINDS.get(run["source"], ())):
        raise HistoryError("history_ineligible")
    # These values come from normalized results built by the supported adapters,
    # never client-submitted snapshots, CSV bytes, raw third-party posts, or model output.
    fields = ("id", "draft_id", "version", "source", "scope", "created_at", "status", "result", "evidence", "analysis")
    stored_run = {key: run[key] for key in fields if key in run}
    stored_run["result"] = _sanitized_result_for_history(run)
    data = {"format": FORMAT, "run": stored_run, "meta": normalize_meta(meta)}
    if len(json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")) > MAX_SNAPSHOT_BYTES:
        raise HistoryError("history_size")
    return data


def unpack(row):
    if row.snapshot["format"] != FORMAT:
        raise HistoryError("history_version")
    return {
        **row.snapshot["run"],
        "meta": normalize_meta(row.snapshot.get("meta")),
        "saved_at": row.saved_at.isoformat(),
        "expires_at": row.expires_at.isoformat(),
    }


def extract_run_language(run: dict) -> str | None:
    source = run.get("source")
    scope = run.get("scope") or {}
    if source in ("unified_360", "discourse", "compare_live"):
        lang = scope.get("language")
        return lang if lang in ("tr", "en") else None
    if source == "text_lab":
        data = (run.get("result") or {}).get("data") or {}
        lang = data.get("language") or scope.get("language")
        return lang if lang in ("tr", "en") else None
    if source == "wiki_pageviews":
        ed = scope.get("edition")
        return ed if ed in ("tr", "en") else None
    if source in ("wiki_explore", "wiki_trends"):
        ed = (scope.get("wiki") or {}).get("edition")
        return ed if ed in ("tr", "en") else None
    if source == "trends":
        geo = scope.get("geography")
        return "tr" if geo == "TR" else ("en" if geo in ("US", "GB", "CA", "AU") else None)
    if source == "explore":
        regions = scope.get("regions") or []
        return "tr" if "TR" in regions else None
    return None


def _peak_from_points(points: list[dict] | None) -> tuple[float | int | None, str | None]:
    if not isinstance(points, list):
        return None, None
    observed = [p for p in points if p.get("status") == "observed" and isinstance(p.get("value"), (int, float))]
    if not observed:
        return None, None
    best = max(observed, key=lambda p: p["value"])
    return best["value"], str(best["date"])[:10]


def _date_bounds_from_points(points: list[dict] | None) -> tuple[str | None, str | None]:
    if not isinstance(points, list) or not points:
        return None, None
    dates = [str(p.get("date"))[:10] for p in points if isinstance(p.get("date"), str)]
    return (min(dates), max(dates)) if dates else (None, None)


def summarize_run_for_compare(run: dict) -> dict:
    """Build a compact, PII-free, excerpt-free summary for /results cards and side-by-side comparison."""
    enriched = ensure_series_signals(run) or run
    source = enriched.get("source")
    scope = enriched.get("scope") or {}
    result = enriched.get("result") or {}
    kind = result.get("kind")
    data = result.get("data") or {}
    analysis = enriched.get("analysis") or {}

    date_start: str | None = None
    date_end: str | None = None
    geo: str | None = None
    primary_peak: dict | None = None
    secondary_peak: dict | None = None
    edit_activity: dict | None = None
    anomalies = data.get("anomalies") if isinstance(data.get("anomalies"), list) else (
        analysis.get("anomalies") if isinstance(analysis.get("anomalies"), list) else []
    )
    peak_lag = data.get("peak_lag") if "peak_lag" in data else analysis.get("peak_lag")
    discourse_block: dict | None = None

    if kind == "unified_360":
        date_start = data.get("start") or scope.get("start")
        date_end = data.get("end") or scope.get("end")
        geo = data.get("geo") or scope.get("geo")
        wiki = data.get("wiki") if isinstance(data.get("wiki"), dict) else None
        trends = data.get("trends") if isinstance(data.get("trends"), dict) else None
        if wiki:
            ws = wiki.get("summary") or {}
            primary_peak = {
                "label": f"Wikipedia: {wiki.get('title', '')}",
                "value": ws.get("peak_views"),
                "date": ws.get("peak_day"),
                "unit": "pageviews",
            }
            if isinstance(wiki.get("edit_activity"), dict):
                ea = wiki["edit_activity"]
                edit_activity = {
                    "total_edits": ea.get("total_edits", 0),
                    "peak_day": ea.get("peak_day"),
                    "peak_edits": ea.get("peak_edits", 0),
                    "peak_ratio": ea.get("peak_ratio", 0),
                }
        if trends:
            val, dt = _peak_from_points(trends.get("points"))
            t_peak = {"label": f"Google Trends: {trends.get('term', '')}", "value": val, "date": dt, "unit": "trends_api_index"}
            if primary_peak is None:
                primary_peak = t_peak
            else:
                secondary_peak = t_peak
        if isinstance(data.get("discourse"), dict):
            discourse_block = data["discourse"]
    elif kind == "wiki_trends":
        wiki = data.get("wiki") or {}
        trends = data.get("trends") or {}
        date_start = wiki.get("start") or (scope.get("wiki") or {}).get("start")
        date_end = wiki.get("end") or (scope.get("wiki") or {}).get("end")
        geo = scope.get("geography") or trends.get("requested_geography")
        ws = wiki.get("summary") or {}
        primary_peak = {"label": f"Wikipedia: {wiki.get('title', '')}", "value": ws.get("peak_views"), "date": ws.get("peak_day"), "unit": "pageviews"}
        val, dt = _peak_from_points(trends.get("points"))
        secondary_peak = {"label": f"Google Trends: {trends.get('term', '')}", "value": val, "date": dt, "unit": "trends_api_index"}
        if isinstance(wiki.get("edit_activity"), dict):
            ea = wiki["edit_activity"]
            edit_activity = {"total_edits": ea.get("total_edits", 0), "peak_day": ea.get("peak_day"),
                             "peak_edits": ea.get("peak_edits", 0), "peak_ratio": ea.get("peak_ratio", 0)}
    elif kind == "wiki_explore":
        wiki = data.get("wiki") or {}
        date_start = wiki.get("start") or (scope.get("wiki") or {}).get("start")
        date_end = wiki.get("end") or (scope.get("wiki") or {}).get("end")
        regions = (scope.get("explore") or {}).get("regions") or []
        geo = regions[0] if regions else None
        ws = wiki.get("summary") or {}
        primary_peak = {"label": wiki.get("title", "Wikipedia"), "value": ws.get("peak_views"), "date": ws.get("peak_day"), "unit": "pageviews"}
        val, dt = _peak_from_points(data.get("explore"))
        secondary_peak = {"label": "Google Trends Explore", "value": val, "date": dt, "unit": "explore_index_points"}
        if isinstance(wiki.get("edit_activity"), dict):
            ea = wiki["edit_activity"]
            edit_activity = {"total_edits": ea.get("total_edits", 0), "peak_day": ea.get("peak_day"),
                             "peak_edits": ea.get("peak_edits", 0), "peak_ratio": ea.get("peak_ratio", 0)}
    elif kind == "wiki_pageviews":
        date_start = data.get("start") or scope.get("start")
        date_end = data.get("end") or scope.get("end")
        ws = data.get("summary") or {}
        primary_peak = {"label": data.get("title", "Wikipedia"), "value": ws.get("peak_views"), "date": ws.get("peak_day"), "unit": "pageviews"}
        if isinstance(data.get("edit_activity"), dict):
            ea = data["edit_activity"]
            edit_activity = {"total_edits": ea.get("total_edits", 0), "peak_day": ea.get("peak_day"),
                             "peak_edits": ea.get("peak_edits", 0), "peak_ratio": ea.get("peak_ratio", 0)}
    elif kind == "wiki_comparison":
        articles = data.get("articles") or []
        date_start = scope.get("start")
        date_end = scope.get("end")
        if len(articles) >= 1:
            a0 = articles[0]
            ws = a0.get("summary") or {}
            primary_peak = {"label": a0.get("title", "Article 1"), "value": ws.get("peak_views"), "date": ws.get("peak_day"), "unit": "pageviews"}
            if isinstance(a0.get("edit_activity"), dict):
                ea = a0["edit_activity"]
                edit_activity = {"total_edits": ea.get("total_edits", 0), "peak_day": ea.get("peak_day"),
                                 "peak_edits": ea.get("peak_edits", 0), "peak_ratio": ea.get("peak_ratio", 0)}
        if len(articles) >= 2:
            a1 = articles[1]
            ws = a1.get("summary") or {}
            secondary_peak = {"label": a1.get("title", "Article 2"), "value": ws.get("peak_views"), "date": ws.get("peak_day"), "unit": "pageviews"}
    elif kind == "trends":
        geo = data.get("requested_geography") or scope.get("geography")
        series = data.get("series") or []
        if series:
            date_start, date_end = _date_bounds_from_points(series[0].get("points"))
            val, dt = _peak_from_points(series[0].get("points"))
            primary_peak = {"label": series[0].get("term", ""), "value": val, "date": dt, "unit": "trends_api_index"}
        if len(series) >= 2:
            val, dt = _peak_from_points(series[1].get("points"))
            secondary_peak = {"label": series[1].get("term", ""), "value": val, "date": dt, "unit": "trends_api_index"}
    elif kind == "explore":
        date_start = data.get("start") or scope.get("start")
        date_end = data.get("end") or scope.get("end")
        regions = scope.get("regions") or []
        geo = ", ".join(regions) if regions else None
        series = data.get("series") or []
        term = scope.get("term") or data.get("term") or ""
        if series:
            val, dt = _peak_from_points(series[0].get("points"))
            primary_peak = {"label": f"{term} ({series[0].get('region', '')})" if len(series) > 1 else term,
                            "value": val, "date": dt, "unit": "explore_index_points"}
        if len(series) >= 2:
            val, dt = _peak_from_points(series[1].get("points"))
            secondary_peak = {"label": f"{term} ({series[1].get('region', '')})", "value": val, "date": dt, "unit": "explore_index_points"}
    elif kind == "discourse":
        discourse_block = data
        collected = data.get("collected_at")
        if isinstance(collected, str) and len(collected) >= 10:
            date_start = date_end = collected[:10]
    elif kind == "compare_live":
        date_start = data.get("start") or scope.get("start")
        date_end = data.get("end") or scope.get("end")
        geo = data.get("geo") or scope.get("geo")
        matrix = data.get("kpi_matrix") if isinstance(data.get("kpi_matrix"), dict) else {}
        by_slot = matrix.get("by_slot") if isinstance(matrix.get("by_slot"), dict) else None
        slot_kpis = list(by_slot.values()) if by_slot else [
            matrix.get("a") if isinstance(matrix.get("a"), dict) else {},
            matrix.get("b") if isinstance(matrix.get("b"), dict) else {},
        ]
        ka = slot_kpis[0] if len(slot_kpis) > 0 and isinstance(slot_kpis[0], dict) else {}
        kb = slot_kpis[1] if len(slot_kpis) > 1 and isinstance(slot_kpis[1], dict) else {}
        topics_list = data.get("topics") if isinstance(data.get("topics"), list) else []
        ta = (topics_list[0] if len(topics_list) > 0 else None) or data.get("topic_a") or scope.get("topic_a") or "A"
        tb = (topics_list[1] if len(topics_list) > 1 else None) or data.get("topic_b") or scope.get("topic_b") or "B"
        wp_a = ka.get("wiki_peak") if isinstance(ka.get("wiki_peak"), dict) else None
        tp_a = ka.get("trends_peak") if isinstance(ka.get("trends_peak"), dict) else None
        wp_b = kb.get("wiki_peak") if isinstance(kb.get("wiki_peak"), dict) else None
        tp_b = kb.get("trends_peak") if isinstance(kb.get("trends_peak"), dict) else None
        if wp_a:
            primary_peak = {"label": f"{ta} (Wiki)", "value": wp_a.get("value"), "date": wp_a.get("date"), "unit": "pageviews"}
        elif tp_a:
            primary_peak = {"label": f"{ta} (Trends)", "value": tp_a.get("value"), "date": tp_a.get("date"), "unit": "trends_api_index"}
        if wp_b:
            secondary_peak = {"label": f"{tb} (Wiki)", "value": wp_b.get("value"), "date": wp_b.get("date"), "unit": "pageviews"}
        elif tp_b:
            secondary_peak = {"label": f"{tb} (Trends)", "value": tp_b.get("value"), "date": tp_b.get("date"), "unit": "trends_api_index"}
        sample_sum = sum(int(k.get("discourse_sample") or 0) for k in slot_kpis if isinstance(k, dict))
        first_tel = next((k.get("nlp_telemetry") for k in slot_kpis if isinstance(k, dict) and k.get("nlp_telemetry")), None)
        discourse_block = {
            "sample_size": sample_sum,
            "hissiyat_profile": None,
            "themes": [],
            "nlp_telemetry": first_tel,
        }
        anomalies = []
    elif kind == "text_lab":
        discourse_block = {
            "sample_size": int(data.get("segment_count") or 0),
            "hissiyat_profile": data.get("hissiyat_profile"),
            "themes": data.get("themes") or [],
            "nlp_telemetry": data.get("nlp_telemetry"),
        }
        primary_peak = {
            "label": str(data.get("input_mode") or "text").upper(),
            "value": int(data.get("word_count") or 0),
            "date": None,
            "unit": "words",
        }
        collected = data.get("collected_at")
        if isinstance(collected, str) and len(collected) >= 10:
            date_start = date_end = collected[:10]

    discourse_sample = int(discourse_block.get("sample_size") or 0) if isinstance(discourse_block, dict) else None
    hissiyat = discourse_block.get("hissiyat_profile") if isinstance(discourse_block, dict) else None
    nlp_telemetry = discourse_block.get("nlp_telemetry") if isinstance(discourse_block, dict) else None
    top_themes = [
        {
            "label": str(t.get("label") or "")[:80],
            "size": int(t.get("size") or 0),
            "share_percent": float(t.get("share_percent") or 0.0),
            "keywords": list(t.get("keywords") or [])[:5],
        }
        for t in (discourse_block.get("themes") or [])[:4]
    ] if isinstance(discourse_block, dict) else []

    return {
        "kind": kind or source,
        "date_start": date_start,
        "date_end": date_end,
        "language": extract_run_language(enriched),
        "geo": geo,
        "primary_peak": primary_peak,
        "secondary_peak": secondary_peak,
        "edit_activity": edit_activity,
        "anomaly_count": len(anomalies),
        "peak_lag": peak_lag,
        "discourse_sample": discourse_sample,
        "hissiyat_profile": hissiyat,
        "nlp_telemetry": nlp_telemetry,
        "top_themes": top_themes,
    }


def update_history_meta(database, owner: str, run_id: str, patch: dict):
    """Update researcher annotations (custom_title, note, tags, pinned) inside existing snapshot JSONB."""
    if database is None:
        raise HistoryError("history_unavailable")
    allowed_keys = {"custom_title", "note", "tags", "pinned"}
    if not isinstance(patch, dict) or set(patch) - allowed_keys:
        raise HistoryError("invalid_meta")
    now = datetime.now(UTC)
    owned = table.c.owner_hash == owner
    with database.connection() as connection, connection.begin():
        lock = int.from_bytes(bytes.fromhex(owner[:16]), "big", signed=True)
        connection.execute(text("SELECT pg_catalog.pg_advisory_xact_lock(:lock)"), {"lock": lock})
        connection.execute(delete(table).where(table.c.expires_at <= now))
        row = connection.execute(
            select(table).where(owned, table.c.run_id == run_id, table.c.expires_at > now)
        ).one_or_none()
        if row is None:
            return None
        current_snap = dict(row.snapshot)
        if current_snap.get("format") != FORMAT:
            raise HistoryError("history_version")
        meta = normalize_meta(current_snap.get("meta"))
        if "custom_title" in patch:
            meta["custom_title"] = _clean_optional_text(patch["custom_title"], MAX_CUSTOM_TITLE)
        if "note" in patch:
            meta["note"] = _clean_optional_text(patch["note"], MAX_NOTE_LENGTH)
        if "tags" in patch:
            meta["tags"] = _clean_tags(patch["tags"])
        if "pinned" in patch:
            if not isinstance(patch["pinned"], bool):
                raise HistoryError("invalid_meta")
            meta["pinned"] = patch["pinned"]
        updated_snap = {**current_snap, "meta": meta}
        if len(json.dumps(updated_snap, ensure_ascii=False, allow_nan=False).encode("utf-8")) > MAX_SNAPSHOT_BYTES:
            raise HistoryError("history_size")
        updated = connection.execute(
            update(table)
            .where(owned, table.c.run_id == run_id)
            .values(snapshot=updated_snap)
            .returning(table)
        ).one()
        return unpack(updated)


def filter_and_sort_history(
    runs: list[dict],
    *,
    q: str | None = None,
    kind: str | None = None,
    language: str | None = None,
    pinned_only: bool = False,
) -> list[dict]:
    """Filter saved runs by search text, study kind, language, and pinned flag; sort pinned first, then newest."""
    allowed_sources = None
    if kind and kind.strip():
        key = kind.strip().lower()
        if key not in KIND_ALIASES:
            return []
        allowed_sources = KIND_ALIASES[key]

    query_fold = q.strip().casefold() if isinstance(q, str) and q.strip() else None
    lang_norm = language.strip().lower() if isinstance(language, str) and language.strip() else None

    filtered: list[dict] = []
    for run in runs:
        meta = normalize_meta(run.get("meta"))
        if pinned_only and not meta["pinned"]:
            continue
        if allowed_sources is not None and run.get("source") not in allowed_sources:
            continue
        if lang_norm in ("tr", "en") and extract_run_language(run) != lang_norm:
            continue
        if query_fold:
            scope = run.get("scope") or {}
            haystack_parts = [
                str(meta.get("custom_title") or ""),
                str(meta.get("note") or ""),
                " ".join(meta.get("tags") or []),
                str(scope.get("topic") or ""),
                str(scope.get("term") or ""),
                str(scope.get("second_term") or ""),
                str(scope.get("title") or ""),
                str(scope.get("second_title") or ""),
                str(scope.get("query") or ""),
                str(scope.get("question") or ""),
                str((scope.get("wiki") or {}).get("title") or ""),
                str((scope.get("explore") or {}).get("term") or ""),
                str(((run.get("result") or {}).get("data") or {}).get("title") or ""),
            ]
            if query_fold not in " ".join(haystack_parts).casefold():
                continue
        filtered.append(run)

    filtered.sort(
        key=lambda r: (
            1 if normalize_meta(r.get("meta"))["pinned"] else 0,
            str(r.get("saved_at") or r.get("created_at") or ""),
        ),
        reverse=True,
    )
    return filtered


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
