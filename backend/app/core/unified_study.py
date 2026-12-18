"""Unified 360° Topic Study orchestrator.

Combines Live Google Trends API, Wikipedia Pageviews + Daily Edit Bursts,
deterministic anomaly / divergence / peak-lag detection, and Live Public
Discourse + Bilingual 4-Dimension Hissiyat NLP in parallel with independent
graceful degradation.
"""

from concurrent.futures import ThreadPoolExecutor, wait as wait_futures
from datetime import UTC, date, datetime, timedelta
import time
from typing import Literal
import unicodedata

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

from app.core.cross_study import TRENDS_API, compare_wiki_trends
from app.core.event_analyst import EventAnalystProvider
from app.core.hybrid_nlp import NlpEngineRequest
from app.core.live_discourse import collect_live_discourse, enrich_discourse_with_semantic_curation
from app.core.research import ResearchError
from app.core.series_analysis import analyze_series
from app.core.wiki_pageviews import (
    FIRST_DAY,
    MAX_DAYS,
    WikiPageviewScope,
    article_title,
    resolve_wiki_choices,
    run_wiki_pageviews,
    select_wiki_choices,
)
from app.trends_preview import run_live_trends_graph

DiscourseSourceLiteral = Literal["bluesky", "mastodon", "lemmy", "hackernews", "wikimedia_talk"]
DEFAULT_DISCOURSE_SOURCES: tuple[DiscourseSourceLiteral, ...] = ("bluesky", "mastodon", "lemmy", "hackernews")
WINDOW_DAYS = {"30d": 30, "60d": 60, "90d": 90}
DEFAULT_UNIFIED_DEADLINE_SECONDS = 22.0
DEFAULT_UNIFIED_GPU_DEADLINE_SECONDS = 44.0


def _clean_topic(value: str) -> str:
    cleaned = " ".join(unicodedata.normalize("NFC", value).split())
    if (not 2 <= len(cleaned) <= 120 or not any(ch.isalnum() for ch in cleaned)
            or any(unicodedata.category(ch).startswith("C") for ch in cleaned)):
        raise ValueError("invalid_topic")
    return cleaned


class Unified360Scope(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)

    source: Literal["unified_360"] = "unified_360"
    topic: str = Field(min_length=2, max_length=120)
    wiki_article: str | None = Field(default=None, max_length=200)
    language: Literal["tr", "en"] = "tr"
    ui_locale: Literal["tr", "en"] | None = None
    geo: str = Field(default="TR", pattern=r"^(?:worldwide|[A-Z]{2}(?:-[A-Z0-9]{1,3})?)$")
    window: Literal["30d", "60d", "90d", "custom"] = "30d"
    start: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    end: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    discourse_sources: list[DiscourseSourceLiteral] = Field(
        default_factory=lambda: list(DEFAULT_DISCOURSE_SOURCES),
        min_length=1,
        max_length=5,
    )
    nlp_engine: Literal["auto", "hybrid_gpu", "lexical"] = "auto"
    question: str | None = Field(default=None, min_length=1, max_length=240, pattern=r"^[^\x00-\x1f\x7f]+$")

    @field_validator("topic")
    @classmethod
    def check_topic(cls, value: str) -> str:
        return _clean_topic(value)

    @field_validator("wiki_article")
    @classmethod
    def check_wiki_article(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return article_title(value)

    @field_validator("question")
    @classmethod
    def check_question(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("question_required")
        return value

    @field_validator("discourse_sources")
    @classmethod
    def unique_sources(cls, value: list[DiscourseSourceLiteral]) -> list[DiscourseSourceLiteral]:
        deduped = list(dict.fromkeys(value))
        if not deduped:
            raise ValueError("discourse_source_required")
        return deduped

    @model_validator(mode="after")
    def resolve_and_validate_dates(self):
        latest = datetime.now(UTC).date() - timedelta(days=2)
        if self.window == "custom":
            if not self.start or not self.end:
                raise ValueError("invalid_pageview_period")
            first, last = date.fromisoformat(self.start), date.fromisoformat(self.end)
            if not FIRST_DAY <= first < last <= latest or (last - first).days >= MAX_DAYS:
                raise ValueError("invalid_pageview_period")
            return self
        if self.start is not None or self.end is not None:
            if not self.start or not self.end:
                raise ValueError("invalid_pageview_period")
            first, last = date.fromisoformat(self.start), date.fromisoformat(self.end)
            if not FIRST_DAY <= first < last <= latest or (last - first).days >= MAX_DAYS:
                raise ValueError("invalid_pageview_period")
            return self
        days = WINDOW_DAYS[self.window]
        end_d = latest
        start_d = max(FIRST_DAY, end_d - timedelta(days=days - 1))
        self.start = start_d.isoformat()
        self.end = end_d.isoformat()
        return self


def _is_disambiguation_or_stub(candidate: dict) -> bool:
    title_fold = str(candidate.get("title", "")).casefold()
    desc_fold = str(candidate.get("description", "")).casefold()
    if any(tag in title_fold for tag in ("(surname)", "(soyadı)", "(disambiguation)", "(anlam ayrımı)")):
        return True
    if any(tag in desc_fold for tag in ("disambiguation page", "wikimedia disambiguation", "anlam ayrımı")):
        return True
    return False


def _candidate_matches_query(candidate: dict, query: str) -> bool:
    q_fold = unicodedata.normalize("NFC", query).replace("İ", "i").replace("I", "ı").casefold().strip()
    if not q_fold:
        return False
    hay = unicodedata.normalize(
        "NFC",
        f"{candidate.get('title', '')} {candidate.get('description', '')}",
    ).replace("İ", "i").replace("I", "ı").casefold()
    if q_fold in hay:
        return True
    tokens = [tok for tok in q_fold.split() if len(tok) >= 3]
    if not tokens:
        return q_fold in hay
    return any(tok in hay for tok in tokens)


def _pick_best_candidate(candidates: list[dict], query: str) -> dict | None:
    if not candidates:
        return None
    q_fold = query.casefold().strip()
    non_stub = [c for c in candidates if not _is_disambiguation_or_stub(c)]
    exact = next((c for c in non_stub if str(c.get("title", "")).casefold() == q_fold), None)
    if exact is not None:
        return exact
    relevant = [c for c in non_stub if _candidate_matches_query(c, query)]
    return relevant[0] if relevant else None


def _default_wiki_runner(scope: Unified360Scope) -> dict:
    requested = scope.wiki_article or scope.topic
    auto_resolved = scope.wiki_article is None
    try:
        wiki_scope = WikiPageviewScope(
            source="wiki_pageviews",
            edition=scope.language,
            title=requested,
            start=scope.start,
            end=scope.end,
        )
    except Exception:
        return {"status": "no_article", "data": None, "error": "invalid_article_title", "auto_resolved": auto_resolved}

    try:
        choices = resolve_wiki_choices(wiki_scope)
        if choices.get("articles"):
            confirmed = {"articles": choices["articles"], "resolved_at": choices["resolved_at"]}
        else:
            slot = (choices.get("slots") or [{}])[0]
            candidates = slot.get("candidates") or []
            best = _pick_best_candidate(candidates, requested)
            if best is None:
                return {
                    "status": "no_article",
                    "data": None,
                    "error": slot.get("reason") or "wiki_article_missing",
                    "auto_resolved": auto_resolved,
                }
            selected = select_wiki_choices(choices, {"title": best["page_id"]})
            confirmed = {"articles": selected["articles"], "resolved_at": selected["resolved_at"]}
        wiki_data = run_wiki_pageviews(wiki_scope, confirmed, include_edits=True)
        return {
            "status": "ok",
            "data": wiki_data,
            "error": None,
            "auto_resolved": auto_resolved,
            "resolved_at": confirmed["resolved_at"],
        }
    except ResearchError as err:
        status = "no_article" if err.code in ("wiki_article_missing", "wiki_no_data", "wiki_disambiguation") else "unavailable"
        return {"status": status, "data": None, "error": err.code, "auto_resolved": auto_resolved}
    except Exception:
        return {"status": "unavailable", "data": None, "error": "wiki_provider_unavailable", "auto_resolved": auto_resolved}


def _default_trends_runner(
    scope: Unified360Scope,
    *,
    trends_key: SecretStr | None,
    fixture_transport=None,
) -> dict:
    if trends_key is None and fixture_transport is None:
        return {"status": "not_configured", "data": None, "error": "trends_not_configured"}
    effective_key = trends_key if trends_key is not None else SecretStr("fixture-key")
    try:
        data = run_live_trends_graph(
            [scope.topic],
            scope.geo,
            scope.start[:7],
            scope.end[:7],
            effective_key,
            graph=fixture_transport,
            fictional=fixture_transport is not None,
        )
        return {"status": "ok", "data": data, "error": None}
    except ResearchError as err:
        return {"status": "unavailable", "data": None, "error": err.code}
    except ValueError:
        return {"status": "unavailable", "data": None, "error": "trends_invalid_scope"}
    except Exception:
        return {"status": "unavailable", "data": None, "error": "provider_unavailable"}


def _default_discourse_runner(
    scope: Unified360Scope,
    *,
    deadline_seconds: float = 14.0,
    configured_nlp_mode: NlpEngineRequest | None = None,
    without_model_mode: bool = False,
    max_neural_segments: int | None = None,
    provider: EventAnalystProvider | None = None,
) -> dict:
    try:
        data = collect_live_discourse(
            scope.topic,
            scope.language,
            list(scope.discourse_sources),
            wiki_title=scope.wiki_article or scope.topic,
            deadline_seconds=deadline_seconds,
            nlp_engine=scope.nlp_engine,
            configured_nlp_mode=configured_nlp_mode,
            without_model_mode=without_model_mode,
            max_neural_segments=max_neural_segments,
        )
        data = enrich_discourse_with_semantic_curation(
            data,
            ui_locale=scope.ui_locale or scope.language,
            provider=provider,
            max_curated=10,
            preserve_full_excerpts_when_no_provider=True,
        )
        status = "ok" if int(data.get("sample_size") or 0) > 0 else "empty"
        return {"status": status, "data": data, "error": None}
    except ResearchError as err:
        return {"status": "unavailable", "data": None, "error": err.code}
    except Exception:
        return {"status": "unavailable", "data": None, "error": "discourse_unavailable"}


def _slice_trends_standalone(trends_data: dict, start: str, end: str) -> dict:
    series_entry = trends_data["series"][0]
    cadence = trends_data["cadence"]
    raw_points = series_entry["points"]
    if cadence == "daily":
        bounded = [p for p in raw_points if start <= p["date"] <= end]
        points = bounded if bounded else raw_points
    else:
        bounded = [p for p in raw_points if start <= p["date"] <= end]
        points = bounded if bounded else raw_points
    return {
        "source": trends_data["source"],
        "measurement": trends_data["measurement"],
        "term": series_entry["term"],
        "requested_geography": trends_data["requested_geography"],
        "geography_label_basis": trends_data["geography_label_basis"],
        "cadence": cadence,
        "cached": trends_data.get("cached", False),
        "points": points,
        "summary": series_entry["summary"],
    }


def _trends_peak(trends_aligned: dict | None) -> dict | None:
    if not isinstance(trends_aligned, dict):
        return None
    observed = [
        p for p in (trends_aligned.get("points") or [])
        if p.get("status") == "observed" and isinstance(p.get("value"), (int, float))
    ]
    if not observed:
        return None
    best = max(observed, key=lambda p: p["value"])
    return {
        "value": best["value"],
        "date": best["date"],
        "term": trends_aligned.get("term") or "",
        "cadence": trends_aligned.get("cadence") or "daily",
    }


def _dominant_hissiyat(discourse: dict | None) -> dict | None:
    if not isinstance(discourse, dict):
        return None
    sample_size = int(discourse.get("sample_size") or 0)
    if sample_size <= 0:
        return None
    profile = discourse.get("hissiyat_profile") or {}
    dims = [d for d in (profile.get("dimensions") or []) if int(d.get("count") or 0) > 0]
    if dims:
        top = max(dims, key=lambda d: (int(d.get("count") or 0), float(d.get("share_percent") or 0.0)))
        return {
            "id": top["id"],
            "count": int(top["count"]),
            "share_percent": float(top["share_percent"]),
        }
    neutral_cnt = int(profile.get("neutral_informational_count", profile.get("unclassified_count", 0)) or 0)
    neutral_pct = float(profile.get("neutral_informational_percent", 0.0) or 0.0)
    return {
        "id": "neutral_informational",
        "count": neutral_cnt,
        "share_percent": neutral_pct,
    }


def run_unified_360(
    scope: Unified360Scope,
    *,
    trends_key: SecretStr | None = None,
    fixture_transport=None,
    wiki_runner=None,
    trends_runner=None,
    discourse_runner=None,
    deadline_seconds: float | None = None,
    configured_nlp_mode: NlpEngineRequest | None = None,
    without_model_mode: bool = False,
    max_neural_segments: int | None = None,
    provider: EventAnalystProvider | None = None,
) -> dict:
    """Execute Wikipedia, Live Google Trends, and Live Discourse in parallel with strict wall-clock deadline."""
    if deadline_seconds is None:
        gpu_active = (
            not without_model_mode
            and scope.nlp_engine != "lexical"
            and (configured_nlp_mode in ("hybrid_gpu", "auto") or scope.nlp_engine == "hybrid_gpu")
        )
        effective_deadline = DEFAULT_UNIFIED_GPU_DEADLINE_SECONDS if gpu_active else DEFAULT_UNIFIED_DEADLINE_SECONDS
    else:
        effective_deadline = float(deadline_seconds)
    budget = max(0.05, effective_deadline)
    sub_discourse_budget = min(14.0, max(0.2, budget * 0.65))
    w_fn = wiki_runner or _default_wiki_runner
    t_fn = trends_runner or (lambda s: _default_trends_runner(s, trends_key=trends_key, fixture_transport=fixture_transport))
    d_fn = discourse_runner or (
        lambda s: _default_discourse_runner(
            s,
            deadline_seconds=sub_discourse_budget,
            configured_nlp_mode=configured_nlp_mode,
            without_model_mode=without_model_mode,
            max_neural_segments=max_neural_segments,
            provider=provider,
        )
    )

    def _safe_call(fn, fallback_error: str):
        try:
            res = fn(scope)
            if isinstance(res, dict) and "status" in res:
                return res
            return {"status": "unavailable", "data": None, "error": fallback_error}
        except ResearchError as err:
            return {"status": "unavailable", "data": None, "error": err.code}
        except Exception:
            return {"status": "unavailable", "data": None, "error": fallback_error}

    # Never use `with ThreadPoolExecutor(...)` here: its `__exit__` calls `shutdown(wait=True)`,
    # which blocks forever if an upstream socket or sub-collector hangs past `budget`.
    pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="u360")
    try:
        wiki_fut = pool.submit(_safe_call, w_fn, "wiki_provider_unavailable")
        trends_fut = pool.submit(_safe_call, t_fn, "provider_unavailable")
        discourse_fut = pool.submit(_safe_call, d_fn, "discourse_unavailable")
        wait_futures((wiki_fut, trends_fut, discourse_fut), timeout=budget)

        def _extract_outcome(fut, timeout_error: str, fallback_error: str) -> dict:
            if not fut.done():
                return {"status": "unavailable", "data": None, "error": timeout_error}
            try:
                val = fut.result(timeout=0)
                return val if isinstance(val, dict) and "status" in val else {"status": "unavailable", "data": None, "error": fallback_error}
            except Exception:
                return {"status": "unavailable", "data": None, "error": fallback_error}

        wiki_outcome = _extract_outcome(wiki_fut, "subcollector_timeout", "wiki_provider_unavailable")
        trends_outcome = _extract_outcome(trends_fut, "subcollector_timeout", "provider_unavailable")
        discourse_outcome = _extract_outcome(discourse_fut, "subcollector_timeout", "discourse_unavailable")
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    wiki_data = wiki_outcome.get("data") if wiki_outcome.get("status") == "ok" else None
    trends_raw = trends_outcome.get("data") if trends_outcome.get("status") == "ok" else None
    discourse_data = discourse_outcome.get("data") if discourse_outcome.get("status") in ("ok", "empty") else None

    trends_aligned: dict | None = None
    paired_days = 0
    direction = None
    directions: list[str] = []
    summaries: list[dict] = []
    anomalies: list[dict] = []
    divergences: list[dict] = []
    peak_lag = None
    trends_ambiguous_zero = 0

    if wiki_data is not None and trends_raw is not None:
        combined = compare_wiki_trends(wiki_data, trends_raw)
        trends_aligned = combined["trends"]
        paired_days = combined["paired_days"]
        direction = combined["direction"]
        directions = combined["directions"]
        summaries = combined["summaries"]
        anomalies = combined["anomalies"]
        divergences = combined["divergences"]
        peak_lag = combined["peak_lag"]
        trends_ambiguous_zero = combined["trends_ambiguous_zero"]
    elif wiki_data is not None:
        sig = analyze_series(
            [wiki_data["points"]],
            "pageviews",
            "daily",
            labels=[f"Wikipedia: {wiki_data.get('title') or scope.topic}"],
        )
        summaries = sig["series"]
        anomalies = sig["anomalies"]
        divergences = sig["divergences"]
        peak_lag = sig["peak_lag"]
    elif trends_raw is not None:
        trends_aligned = _slice_trends_standalone(trends_raw, scope.start, scope.end)
        sig = analyze_series(
            [trends_aligned["points"]],
            TRENDS_API,
            trends_aligned["cadence"],
            labels=[f"Google Trends: {trends_aligned['term']}"],
        )
        summaries = sig["series"]
        anomalies = sig["anomalies"]
        divergences = sig["divergences"]
        peak_lag = sig["peak_lag"]
        trends_ambiguous_zero = sum(p["value"] == 0 for p in trends_aligned["points"])

    edit_activity = wiki_data.get("edit_activity") if isinstance(wiki_data, dict) else None
    wiki_summary = wiki_data.get("summary") if isinstance(wiki_data, dict) else None

    kpis = {
        "peak_attention": {
            "wiki": {
                "value": wiki_summary["peak_views"],
                "date": wiki_summary["peak_day"],
                "title": wiki_data["title"],
                "total": wiki_summary["total"],
            } if isinstance(wiki_summary, dict) else None,
            "trends": _trends_peak(trends_aligned),
        },
        "edit_bursts": {
            "total_edits": edit_activity["total_edits"],
            "active_days": edit_activity["active_days"],
            "peak_day": edit_activity["peak_day"],
            "peak_edits": edit_activity["peak_edits"],
            "peak_ratio": edit_activity["peak_ratio"],
        } if isinstance(edit_activity, dict) else None,
        "peak_lag": peak_lag,
        "anomaly_count": len(anomalies),
        "discourse_sample": int(discourse_data.get("sample_size") or 0) if isinstance(discourse_data, dict) else 0,
        "dominant_hissiyat": _dominant_hissiyat(discourse_data),
    }

    return {
        "topic": scope.topic,
        "language": scope.language,
        "geo": scope.geo,
        "window": scope.window,
        "start": scope.start,
        "end": scope.end,
        "wiki_auto_resolved": bool(wiki_outcome.get("auto_resolved", scope.wiki_article is None)),
        "sub_status": {
            "wiki": {"status": wiki_outcome["status"], "error": wiki_outcome.get("error")},
            "trends": {"status": trends_outcome["status"], "error": trends_outcome.get("error")},
            "discourse": {"status": discourse_outcome["status"], "error": discourse_outcome.get("error")},
        },
        "wiki": wiki_data,
        "trends": trends_aligned,
        "paired_days": paired_days,
        "direction": direction,
        "directions": directions,
        "summaries": summaries,
        "trends_ambiguous_zero": trends_ambiguous_zero,
        "anomalies": anomalies,
        "divergences": divergences,
        "peak_lag": peak_lag,
        "discourse": discourse_data,
        "kpis": kpis,
        "resolved_at": wiki_outcome.get("resolved_at"),
        "collected_at": datetime.now(UTC).isoformat(),
    }
