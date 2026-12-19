"""Live Multi-Topic Comparison Engine (2 to 4 Topics — Milestone 9).

Runs 2 to 4 full 360° topic studies concurrently (parallel network I/O + thread-safe shared
RTX 3060 Qwen2.5-3B lock dynamically capped to <= 42 total GPU-scored segments across all
sides, calling `torch.cuda.empty_cache()` cleanly afterward), computes product-comparison-
style diffs (aligned multi-line timelines, 4-dimension Hissiyat face-off, shared vs. unique
themes across slots A..D, KPI comparison matrix), and supports an optional Gemini Flash
comparative synthesis brief.

Privacy invariant: raw social posts/excerpts stay strictly in RAM and are stripped across
all sides (A..D + legacy side_a/side_b) before PostgreSQL persistence or export.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, wait as wait_futures
from datetime import UTC, date, datetime, timedelta
import hashlib
import json
import re
import threading
import time
from typing import Literal
import unicodedata

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

from app.core.event_analyst import (
    AnalystError,
    EventAnalystProvider,
    _provider_cache_tag,
    call_provider_analyze,
    sanitize_detail,
)
from app.core.hybrid_nlp import NlpEngineRequest, release_cuda_cache
from app.core.live_discourse import _normalize_punctuation, _sanitize_monolingual_prose, _select_diverse_excerpts
from app.core.pii_scrub import scrub_pii
from app.core.topic_model import combined_stop_words
from app.core.unified_study import (
    DEFAULT_DISCOURSE_SOURCES,
    WINDOW_DAYS,
    DiscourseSourceLiteral,
    Unified360Scope,
    _clean_topic,
    run_unified_360,
)
from app.core.wiki_pageviews import FIRST_DAY, MAX_DAYS, article_title

COMPARE_SLOTS: tuple[Literal["A", "B", "C", "D"], ...] = ("A", "B", "C", "D")
COMPARE_TOTAL_GPU_CAP = 42
COMPARE_PER_SIDE_CAP_BY_COUNT: dict[int, int] = {2: 20, 3: 14, 4: 10}
DEFAULT_COMPARE_DEADLINE_SECONDS = 44.0
DEFAULT_COMPARE_GPU_DEADLINE_SECONDS = 104.0
COMPARE_BRIEF_CACHE_TTL_SECONDS = 30 * 60
COMPARE_BRIEF_CACHE_MAX_ENTRIES = 64

_COMPARE_CACHE_LOCK = threading.Lock()
_COMPARE_BRIEF_CACHE: dict[tuple, tuple[float, dict]] = {}


def clear_compare_brief_cache() -> None:
    with _COMPARE_CACHE_LOCK:
        _COMPARE_BRIEF_CACHE.clear()

COMPARE_HISSIYAT_ORDER: tuple[str, ...] = (
    "need_question",
    "positive_support",
    "concern_critique",
    "experience",
    "neutral_informational",
)


def per_side_neural_cap(topic_count: int) -> int:
    """Return per-topic GPU scoring cap keeping total GPU load <= 42 posts across all topics."""
    count = max(2, min(4, int(topic_count)))
    return COMPARE_PER_SIDE_CAP_BY_COUNT.get(count, max(8, COMPARE_TOTAL_GPU_CAP // count))


def _norm_term(raw: str) -> str:
    cleaned = unicodedata.normalize("NFC", raw).replace("İ", "i").replace("I", "ı").lower().strip()
    return " ".join(cleaned.split())


class LiveCompareScope(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)

    source: Literal["compare_live"] = "compare_live"
    topics: list[str] | None = Field(default=None, min_length=2, max_length=4)
    wiki_articles: list[str | None] | None = Field(default=None, max_length=4)
    # Backward-compatible 2-way fields (auto-synced with topics[0..1])
    topic_a: str | None = Field(default=None, min_length=2, max_length=120)
    topic_b: str | None = Field(default=None, min_length=2, max_length=120)
    wiki_article_a: str | None = Field(default=None, max_length=200)
    wiki_article_b: str | None = Field(default=None, max_length=200)
    language: Literal["tr", "en"] = "tr"
    ui_locale: Literal["tr", "en"] | None = None
    geo: str = Field(default="worldwide")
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

    @field_validator("topic_a", "topic_b")
    @classmethod
    def check_legacy_topic(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_topic(value)

    @field_validator("topics")
    @classmethod
    def check_topics_list(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        if not 2 <= len(value) <= 4:
            raise ValueError("invalid_topic_count")
        return [_clean_topic(item) for item in value]

    @field_validator("wiki_article_a", "wiki_article_b")
    @classmethod
    def check_wiki_article(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return article_title(value)

    @field_validator("wiki_articles")
    @classmethod
    def check_wiki_articles(cls, value: list[str | None] | None) -> list[str | None] | None:
        if value is None:
            return None
        cleaned: list[str | None] = []
        for item in value:
            if item is None or not item.strip():
                cleaned.append(None)
            else:
                cleaned.append(article_title(item))
        return cleaned

    @field_validator("geo")
    @classmethod
    def normalize_geo(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            return "worldwide"
        if not re.fullmatch(r"(?:worldwide|[A-Z]{2}(?:-[A-Z0-9]{1,3})?)", cleaned):
            raise ValueError("invalid_geo")
        return cleaned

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
    def validate_topics_and_dates(self):
        if self.topics is not None:
            resolved_topics = list(self.topics)
            raw_wikis = list(self.wiki_articles or [])
            while len(raw_wikis) < len(resolved_topics):
                raw_wikis.append(None)
            resolved_wikis = raw_wikis[: len(resolved_topics)]
            if resolved_wikis[0] is None and self.wiki_article_a is not None:
                resolved_wikis[0] = self.wiki_article_a
            if resolved_wikis[1] is None and self.wiki_article_b is not None:
                resolved_wikis[1] = self.wiki_article_b
        else:
            if not self.topic_a or not self.topic_b:
                raise ValueError("invalid_topic")
            resolved_topics = [self.topic_a, self.topic_b]
            resolved_wikis = [self.wiki_article_a, self.wiki_article_b]

        normed = [_norm_term(t) for t in resolved_topics]
        if len(set(normed)) != len(normed):
            raise ValueError("distinct_topics_required")

        self.topics = resolved_topics
        self.wiki_articles = resolved_wikis
        self.topic_a = resolved_topics[0]
        self.topic_b = resolved_topics[1]
        self.wiki_article_a = resolved_wikis[0]
        self.wiki_article_b = resolved_wikis[1]

        latest = datetime.now(UTC).date() - timedelta(days=2)
        if self.window == "custom" or self.start is not None or self.end is not None:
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

    def resolved_topics(self) -> list[str]:
        return list(self.topics or [self.topic_a or "", self.topic_b or ""])

    def child_scopes(self) -> list[Unified360Scope]:
        topics = self.resolved_topics()
        wikis = list(self.wiki_articles or [None] * len(topics))
        return [
            Unified360Scope(
                source="unified_360",
                topic=topic,
                wiki_article=wikis[idx] if idx < len(wikis) else None,
                language=self.language,
                ui_locale=self.ui_locale,
                geo=self.geo,
                window=self.window,
                start=self.start,
                end=self.end,
                discourse_sources=list(self.discourse_sources),
                nlp_engine=self.nlp_engine,
                question=self.question,
            )
            for idx, topic in enumerate(topics)
        ]

    def child_scope_a(self) -> Unified360Scope:
        return self.child_scopes()[0]

    def child_scope_b(self) -> Unified360Scope:
        return self.child_scopes()[1]


def _observed_map(points: list[dict] | None) -> dict[str, float]:
    out: dict[str, float] = {}
    for pt in points or []:
        if not isinstance(pt, dict):
            continue
        raw_date = str(pt.get("date") or "")[:10]
        if not raw_date or pt.get("status") != "observed":
            continue
        val = pt.get("value")
        if isinstance(val, (int, float)):
            out[raw_date] = float(val)
    return out


def build_aligned_series(side_studies: list[dict], legacy_side_b: dict | None = None) -> dict:
    """Align daily Google Trends and Wikipedia Pageviews timelines for 2–4 topics."""
    studies = [side_studies, legacy_side_b] if isinstance(side_studies, dict) and legacy_side_b is not None else list(side_studies)
    slots = list(COMPARE_SLOTS[: len(studies)])

    trends_maps: dict[str, dict[str, float]] = {}
    wiki_maps: dict[str, dict[str, float]] = {}
    cadence = "daily"
    for slot, study in zip(slots, studies, strict=True):
        t_obj = study.get("trends") if isinstance(study.get("trends"), dict) else None
        w_obj = study.get("wiki") if isinstance(study.get("wiki"), dict) else None
        if t_obj and t_obj.get("cadence") and cadence == "daily":
            cadence = str(t_obj["cadence"])
        trends_maps[slot] = _observed_map((t_obj or {}).get("points"))
        wiki_maps[slot] = _observed_map((w_obj or {}).get("points"))

    trends_dates = sorted({d for m in trends_maps.values() for d in m.keys()})
    wiki_dates = sorted({d for m in wiki_maps.values() for d in m.keys()})

    def _point(d: str, maps: dict[str, dict[str, float]]) -> dict:
        values = {slot: maps[slot].get(d) for slot in slots}
        pt: dict[str, object] = {
            "date": d,
            "values": values,
            "a": values.get("A"),
            "b": values.get("B"),
        }
        if "C" in values:
            pt["c"] = values["C"]
        if "D" in values:
            pt["d"] = values["D"]
        return pt

    trends_points = [_point(d, trends_maps) for d in trends_dates]
    wiki_points = [_point(d, wiki_maps) for d in wiki_dates]

    return {
        "slots": slots,
        "trends": trends_points,
        "wiki": wiki_points,
        "trends_cadence": cadence,
        "trends_days": len(trends_points),
        "wiki_days": len(wiki_points),
    }


def _profile_lookup(side: dict) -> dict[str, tuple[float, int]]:
    discourse = side.get("discourse") if isinstance(side.get("discourse"), dict) else {}
    profile = discourse.get("hissiyat_profile") if isinstance(discourse.get("hissiyat_profile"), dict) else {}
    out: dict[str, tuple[float, int]] = {}
    for dim in profile.get("dimensions") or []:
        if isinstance(dim, dict) and dim.get("id"):
            out[str(dim["id"])] = (
                round(float(dim.get("share_percent") or 0.0), 1),
                int(dim.get("count") or 0),
            )
    neutral_count = int(profile.get("neutral_informational_count", profile.get("unclassified_count", 0)) or 0)
    neutral_pct = round(float(profile.get("neutral_informational_percent") or 0.0), 1)
    out["neutral_informational"] = (neutral_pct, neutral_count)
    return out


def build_hissiyat_diff(side_studies: list[dict], legacy_side_b: dict | None = None) -> list[dict]:
    """Compute 4-dimension + neutral Hissiyat face-off metrics across 2–4 topics."""
    studies = [side_studies, legacy_side_b] if isinstance(side_studies, dict) and legacy_side_b is not None else list(side_studies)
    slots = list(COMPARE_SLOTS[: len(studies)])
    maps = {slot: _profile_lookup(study) for slot, study in zip(slots, studies, strict=True)}

    rows: list[dict] = []
    for dim_id in COMPARE_HISSIYAT_ORDER:
        by_slot: dict[str, dict[str, float | int]] = {}
        pcts: list[tuple[str, float]] = []
        for slot in slots:
            pct, cnt = maps[slot].get(dim_id, (0.0, 0))
            by_slot[slot] = {"pct": pct, "count": cnt}
            pcts.append((slot, pct))

        max_pct = max(val for _, val in pcts) if pcts else 0.0
        min_pct = min(val for _, val in pcts) if pcts else 0.0
        spread = round(max_pct - min_pct, 1)

        sorted_pcts = sorted(pcts, key=lambda pair: pair[1], reverse=True)
        if len(sorted_pcts) >= 2 and (sorted_pcts[0][1] - sorted_pcts[1][1]) >= 0.5:
            leader_slot: Literal["A", "B", "C", "D", "tie"] = sorted_pcts[0][0]  # type: ignore[assignment]
        else:
            leader_slot = "tie"

        pct_a = float(by_slot["A"]["pct"])
        count_a = int(by_slot["A"]["count"])
        pct_b = float(by_slot["B"]["pct"])
        count_b = int(by_slot["B"]["count"])
        delta = round(pct_a - pct_b, 1)
        if delta >= 0.5:
            legacy_leader: Literal["a", "b", "tie"] = "a"
        elif delta <= -0.5:
            legacy_leader = "b"
        else:
            legacy_leader = "tie"

        rows.append({
            "id": dim_id,
            "by_slot": by_slot,
            "leader_slot": leader_slot,
            "spread": spread,
            "pct_a": pct_a,
            "count_a": count_a,
            "pct_b": pct_b,
            "count_b": count_b,
            "delta_pct": delta,
            "leader": legacy_leader,
        })
    return rows


def _extract_theme_weights(side: dict, excluded_tokens: set[str], stop_words: set[str]) -> dict[str, tuple[str, int]]:
    """Extract normalized theme terms -> (display_term, support) from discourse keywords & NMF themes."""
    discourse = side.get("discourse") if isinstance(side.get("discourse"), dict) else {}
    weights: dict[str, tuple[str, int]] = {}

    def _add(term_raw: str, support: int) -> None:
        norm = _norm_term(term_raw)
        if not norm or len(norm) < 3:
            return
        parts = [p for p in re.findall(r"(?u)\b[^\W\d_]{2,}\b", norm)]
        if not parts:
            return
        if all(p in stop_words or p in excluded_tokens for p in parts):
            return
        if len(parts) == 1 and (parts[0] in stop_words or parts[0] in excluded_tokens or len(parts[0]) < 3):
            return
        prev = weights.get(norm)
        if prev is None or support > prev[1]:
            weights[norm] = (norm, max(1, int(support)))

    for kw in discourse.get("top_keywords") or []:
        if isinstance(kw, dict) and isinstance(kw.get("term"), str):
            _add(kw["term"], int(kw.get("doc_count") or 1))

    for theme in discourse.get("themes") or []:
        if not isinstance(theme, dict):
            continue
        size = int(theme.get("size") or 1)
        for kw in theme.get("keywords") or []:
            if isinstance(kw, str):
                _add(kw, size)

    return weights


def build_theme_diff(
    side_studies: list[dict],
    topics: list[str] | dict,
    legacy_topic_a: str | None = None,
    legacy_topic_b: str | None = None,
) -> dict:
    """Split discourse concepts across 2–4 topics into shared_themes (2+ topics) and unique_by_slot."""
    # Support legacy 4-arg call build_theme_diff(side_a, side_b, topic_a, topic_b) cleanly.
    if isinstance(side_studies, dict) and isinstance(topics, dict):
        studies = [side_studies, topics]
        topic_list = [legacy_topic_a or "", legacy_topic_b or ""]
    else:
        studies = list(side_studies)
        topic_list = list(topics) if isinstance(topics, list) else []

    slots = list(COMPARE_SLOTS[: len(studies)])
    stops = set(combined_stop_words())
    topic_tokens = {
        tok
        for topic in topic_list
        for tok in re.findall(r"(?u)\b[^\W\d_]{2,}\b", _norm_term(topic))
        if len(tok) >= 2
    }

    weights_by_slot = {
        slot: _extract_theme_weights(study, topic_tokens, stops)
        for slot, study in zip(slots, studies, strict=True)
    }

    term_slots: dict[str, list[str]] = {}
    for slot in slots:
        for key in weights_by_slot[slot]:
            term_slots.setdefault(key, []).append(slot)

    shared_raw = []
    unique_by_slot: dict[str, list[dict]] = {slot: [] for slot in slots}

    for key, owning_slots in term_slots.items():
        if len(owning_slots) >= 2:
            support_by_slot = {s: weights_by_slot[s][key][1] for s in owning_slots}
            total_support = sum(support_by_slot.values())
            display = weights_by_slot[owning_slots[0]][key][0]
            shared_raw.append({
                "term": display,
                "slots": owning_slots,
                "support_by_slot": support_by_slot,
                "total_support": total_support,
                "support_a": support_by_slot.get("A", 0),
                "support_b": support_by_slot.get("B", 0),
            })
        else:
            s = owning_slots[0]
            unique_by_slot[s].append({
                "term": weights_by_slot[s][key][0],
                "support": weights_by_slot[s][key][1],
            })

    shared = sorted(
        shared_raw,
        key=lambda item: (len(item["slots"]), item["total_support"], item["term"]),
        reverse=True,
    )[:10]

    for slot in slots:
        unique_by_slot[slot] = sorted(
            unique_by_slot[slot],
            key=lambda item: (item["support"], item["term"]),
            reverse=True,
        )[:8]

    return {
        "shared_themes": shared,
        "unique_by_slot": unique_by_slot,
        "unique_a_themes": unique_by_slot.get("A", []),
        "unique_b_themes": unique_by_slot.get("B", []),
    }


def _side_kpi(side: dict) -> dict:
    kpis = side.get("kpis") if isinstance(side.get("kpis"), dict) else {}
    peak_att = kpis.get("peak_attention") if isinstance(kpis.get("peak_attention"), dict) else {}
    wiki_peak = peak_att.get("wiki") if isinstance(peak_att.get("wiki"), dict) else None
    trends_peak = peak_att.get("trends") if isinstance(peak_att.get("trends"), dict) else None
    edits = kpis.get("edit_bursts") if isinstance(kpis.get("edit_bursts"), dict) else None
    anomalies = side.get("anomalies") if isinstance(side.get("anomalies"), list) else []
    merged_dates = sorted({str(a.get("date") or "")[:10] for a in anomalies if isinstance(a, dict) and a.get("date")})
    discourse = side.get("discourse") if isinstance(side.get("discourse"), dict) else {}
    return {
        "topic": side.get("topic"),
        "wiki_peak": wiki_peak,
        "trends_peak": trends_peak,
        "wiki_edits": edits,
        "merged_anomaly_dates": len(merged_dates),
        "anomaly_count": len(anomalies),
        "peak_lag": side.get("peak_lag"),
        "discourse_sample": int(discourse.get("sample_size") or 0),
        "filtering_funnel": discourse.get("filtering_funnel"),
        "nlp_engine": discourse.get("nlp_engine"),
        "gpu_accelerated": bool(discourse.get("gpu_accelerated", False)),
        "model_label_tr": discourse.get("model_label_tr"),
        "model_label_en": discourse.get("model_label_en"),
        "nlp_telemetry": discourse.get("nlp_telemetry"),
        "dominant_hissiyat": kpis.get("dominant_hissiyat"),
        "sub_status": side.get("sub_status"),
    }


def _rank_leader(values: list[tuple[str, float | int | None]]) -> str | None:
    valid = [(slot, float(v)) for slot, v in values if isinstance(v, (int, float))]
    if len(valid) < 2:
        return None
    valid.sort(key=lambda pair: pair[1], reverse=True)
    if valid[0][1] == valid[1][1]:
        return "tie"
    return valid[0][0]


def build_kpi_matrix(side_studies: list[dict], legacy_side_b: dict | None = None) -> dict:
    studies = [side_studies, legacy_side_b] if isinstance(side_studies, dict) and legacy_side_b is not None else list(side_studies)
    slots = list(COMPARE_SLOTS[: len(studies)])
    by_slot = {slot: _side_kpi(study) for slot, study in zip(slots, studies, strict=True)}

    wiki_leader_slot = _rank_leader([(s, (by_slot[s]["wiki_peak"] or {}).get("total")) for s in slots])
    trends_leader_slot = _rank_leader([(s, (by_slot[s]["trends_peak"] or {}).get("value")) for s in slots])

    def _legacy_leader(slot_val: str | None) -> Literal["a", "b", "tie"] | None:
        if slot_val == "A":
            return "a"
        if slot_val == "B":
            return "b"
        if slot_val == "tie":
            return "tie"
        return None

    return {
        "by_slot": by_slot,
        "a": by_slot["A"],
        "b": by_slot["B"],
        "leaders": {
            "wiki_total": _legacy_leader(wiki_leader_slot),
            "trends_peak": _legacy_leader(trends_leader_slot),
            "wiki_total_slot": wiki_leader_slot,
            "trends_peak_slot": trends_leader_slot,
        },
    }


def _compact_side_entry(slot: str, topic: str, study: dict, kpi: dict) -> dict:
    discourse = study.get("discourse") if isinstance(study.get("discourse"), dict) else {}
    return {
        "slot": slot,
        "topic": topic,
        "child_run_id": None,
        "kpi": kpi,
        "hissiyat_profile": discourse.get("hissiyat_profile"),
        "themes": discourse.get("themes") or [],
        "top_keywords": discourse.get("top_keywords") or [],
        "filtering_funnel": discourse.get("filtering_funnel"),
        "hidden_low_quality_or_profane": int(discourse.get("hidden_low_quality_or_profane") or 0),
        "nlp_telemetry": discourse.get("nlp_telemetry"),
        "collective_summary": discourse.get("collective_summary"),
        "semantic_curated": bool(discourse.get("semantic_curated")),
        "sparse_curated_voices": bool(discourse.get("sparse_curated_voices")),
        "sub_status": study.get("sub_status"),
        "excerpts": discourse.get("excerpts") or [],
        "excerpts_stripped_on_save": False,
    }


def run_live_compare_study(
    scope: LiveCompareScope,
    *,
    trends_key: SecretStr | None = None,
    fixture_transport=None,
    side_runner=None,
    deadline_seconds: float | None = None,
    configured_nlp_mode: NlpEngineRequest | None = None,
    without_model_mode: bool = False,
    max_neural_segments_per_side: int | None = None,
    provider: EventAnalystProvider | None = None,
) -> dict:
    """Execute 2–4 360° studies concurrently with bounded GPU budget (<= 42 total) and structured diffs."""
    child_scopes = scope.child_scopes()
    topic_count = len(child_scopes)
    effective_cap = (
        int(max_neural_segments_per_side)
        if max_neural_segments_per_side is not None
        else per_side_neural_cap(topic_count)
    )

    gpu_active = (
        not without_model_mode
        and scope.nlp_engine != "lexical"
        and (configured_nlp_mode in ("hybrid_gpu", "auto") or scope.nlp_engine == "hybrid_gpu")
    )
    effective_deadline = (
        float(deadline_seconds)
        if deadline_seconds is not None
        else (DEFAULT_COMPARE_GPU_DEADLINE_SECONDS if gpu_active else DEFAULT_COMPARE_DEADLINE_SECONDS)
    )
    budget = max(0.1, effective_deadline)
    per_side_budget = max(0.1, budget * 0.92)

    def _run_side(child_scope: Unified360Scope) -> dict:
        if side_runner is not None:
            return side_runner(child_scope)
        return run_unified_360(
            child_scope,
            trends_key=trends_key,
            fixture_transport=fixture_transport,
            deadline_seconds=per_side_budget,
            configured_nlp_mode=configured_nlp_mode,
            without_model_mode=without_model_mode,
            max_neural_segments=effective_cap,
            provider=provider,
        )

    def _fallback_side(child_scope: Unified360Scope, error_code: str) -> dict:
        return {
            "topic": child_scope.topic,
            "language": child_scope.language,
            "geo": child_scope.geo,
            "window": child_scope.window,
            "start": child_scope.start,
            "end": child_scope.end,
            "wiki_auto_resolved": child_scope.wiki_article is None,
            "sub_status": {
                "wiki": {"status": "unavailable", "error": error_code},
                "trends": {"status": "unavailable", "error": error_code},
                "discourse": {"status": "unavailable", "error": error_code},
            },
            "wiki": None,
            "trends": None,
            "paired_days": 0,
            "direction": None,
            "directions": [],
            "summaries": [],
            "trends_ambiguous_zero": 0,
            "anomalies": [],
            "divergences": [],
            "peak_lag": None,
            "discourse": None,
            "kpis": {
                "peak_attention": {"wiki": None, "trends": None},
                "edit_bursts": None,
                "peak_lag": None,
                "anomaly_count": 0,
                "discourse_sample": 0,
                "dominant_hissiyat": None,
            },
            "resolved_at": None,
            "collected_at": datetime.now(UTC).isoformat(),
        }

    pool = ThreadPoolExecutor(max_workers=topic_count, thread_name_prefix="cmp-live")
    try:
        futures = [pool.submit(_run_side, cs) for cs in child_scopes]
        wait_futures(futures, timeout=budget)

        def _extract(fut, child_scope: Unified360Scope) -> dict:
            if not fut.done():
                return _fallback_side(child_scope, "compare_timeout")
            try:
                val = fut.result(timeout=0)
                return val if isinstance(val, dict) else _fallback_side(child_scope, "compare_unavailable")
            except Exception:
                return _fallback_side(child_scope, "compare_unavailable")

        raw_studies = [_extract(fut, cs) for fut, cs in zip(futures, child_scopes, strict=True)]
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
        release_cuda_cache()

    topics = [cs.topic for cs in child_scopes]
    slots = list(COMPARE_SLOTS[: topic_count])
    aligned_series = build_aligned_series(raw_studies)
    hissiyat_diff = build_hissiyat_diff(raw_studies)
    theme_diff = build_theme_diff(raw_studies, topics)
    kpi_matrix = build_kpi_matrix(raw_studies)

    sides = [
        _compact_side_entry(slot, topic, study, kpi_matrix["by_slot"][slot])
        for slot, topic, study in zip(slots, topics, raw_studies, strict=True)
    ]

    return {
        "topics": topics,
        "topic_a": topics[0],
        "topic_b": topics[1],
        "language": scope.language,
        "geo": scope.geo,
        "window": scope.window,
        "start": scope.start,
        "end": scope.end,
        "run_id_a": None,
        "run_id_b": None,
        "child_run_ids": {slot: None for slot in slots},
        "sides": sides,
        "side_a": raw_studies[0],
        "side_b": raw_studies[1],
        # Internal transient reference for registering all 2–4 child 360° runs in the session;
        # popped by the API route before serializing the compare_live payload.
        "_child_studies": raw_studies,
        "aligned_series": aligned_series,
        "hissiyat_diff": hissiyat_diff,
        "theme_diff": theme_diff,
        "kpi_matrix": kpi_matrix,
        "gpu_cap_per_side": effective_cap,
        "excerpts_stripped_on_save": False,
        "collected_at": datetime.now(UTC).isoformat(),
    }


def _compare_brief_prompt(language: Literal["tr", "en"], topics: list[str]) -> str:
    joined = " vs. ".join(topics)
    count = len(topics)
    if language == "tr":
        return (
            f"Sen Hissiyat'ın sade ve doğrudan yazan Karşılaştırmalı Veri Gazeteciliği Editörüsün. {count} konuyu ({joined}) "
            "kıyaslayan kısa, somut ve 3 saniyede taranabilecek bir Türkçe sentez yaz.\n"
            "KESİN KURALLAR:\n"
            "1. KISA VE SOMUT (`summary`): Tam 2–3 kısa, etken cümle (her cümle en fazla ~18–22 kelime). "
            "Hangi konunun daha fazla ilgi çektiğini, zirvelerin ne zaman ayrıştığını ve insan yorumlarındaki somut ton farkını "
            "gerçek adlar ve tarihlerle yaz; grafikteki ham yüzdeleri sırayla okuma.\n"
            "2. KLİŞE VE DOLGU YASAĞI: ASLA 'dengeli bir görünüm sergiledi', 'yoğun tartışma yürütmektedir', "
            "'kitle hareketliliği', 'portre odaklı', 'kanıtladı', 'merak uyandırdı', 'büyük yankı uyandırdı' gibi "
            "soyut bürokratik kalıplar kullanma.\n"
            "3. TAMAMEN TÜRKÇE: İngilizce arayüz etiketleri ('Positive & Support', 'Need & Question', 'neutral') kullanma.\n"
            "4. SIFIR UYDURMA: Yalnızca sağlanan özet verilerdeki somut bulgulara dayan; veri yoksa dürüstçe belirt.\n"
            "5. TARANABİLİR ETİKETLİ MADDELER (`contrast_bullets`): Tam 3 madde ver ve her maddeyi mutlaka "
            "'Kısa Etiket: 1 cümlelik somut karşılaştırma' biçiminde yaz (ör. 'Dikkat Ölçeği: ...', 'Zirve Zamanlaması: ...', 'Söylem Farkı: ...').\n"
            "6. `caveat` alanında 1 kısa cümlelik metodolojik sınır notu ver (örneklem büyüklüğü ve nedensellik uyarısı).\n"
            "YALNIZCA bu JSON şemasını döndür:\n"
            "{\n"
            '  "headline": "Konular arasındaki ana ayrışmayı özetleyen kısa, somut başlık",\n'
            '  "summary": "2–3 kısa, somut ve etken Türkçe cümle.",\n'
            '  "contrast_bullets": [\n'
            '    "Dikkat Ölçeği: Somut 1 cümlelik karşılaştırma.",\n'
            '    "Zirve Zamanlaması: Somut 1 cümlelik karşılaştırma.",\n'
            '    "Söylem Farkı: Somut 1 cümlelik karşılaştırma."\n'
            "  ],\n"
            '  "caveat": "1 kısa cümlelik metodolojik sınır notu"\n'
            "}"
        )
    return (
        f"You are Hissiyat's plainspoken Comparative Data-Journalism Editor. Write a sharp, concrete, "
        f"3-second-scannable English synthesis contrasting all {count} topics ({joined}).\n"
        "STRICT RULES:\n"
        "1. COMPACT & CONCRETE (`summary`): Write strictly 2–3 short, active sentences (max ~18–22 words each). "
        "Name concrete attention leaders, peak dates, and tone differences—never mechanically recite bar-chart percentages.\n"
        "2. ZERO FILLER CLICHÉS: NEVER use vague fluff like 'balanced landscape', 'dynamic interplay', "
        "'underscores the growing', 'sparked widespread curiosity', or 'testament to'.\n"
        "3. CLEAN ENGLISH: Do not leak internal field names or Turkish labels.\n"
        "4. ZERO HALLUCINATION: Base every claim strictly on the supplied aggregates and excerpts.\n"
        "5. SCANNABLE LABELED BULLETS (`contrast_bullets`): Return strictly 3 bullets formatted as "
        "'Short Label: concrete 1-sentence contrast' (e.g., 'Attention Scale: ...', 'Peak Timing: ...', 'Tone Divergence: ...').\n"
        "6. Include a 1-sentence methodological caveat (sample size and non-causation) strictly inside `caveat`.\n"
        "Return ONLY valid JSON matching this schema:\n"
        "{\n"
        '  "headline": "Short, concrete 1-line headline capturing the core contrast",\n'
        '  "summary": "2–3 short, active English sentences contrasting scale, timing, and public tone.",\n'
        '  "contrast_bullets": [\n'
        '    "Attention Scale: Concrete 1-sentence contrast.",\n'
        '    "Peak Timing: Concrete 1-sentence contrast.",\n'
        '    "Tone Divergence: Concrete 1-sentence contrast."\n'
        "  ],\n"
        '  "caveat": "1-sentence methodological caveat"\n'
        "}"
    )


def generate_compare_brief(
    run: dict,
    language: Literal["tr", "en"],
    *,
    provider: EventAnalystProvider | None = None,
    provider_error: AnalystError | None = None,
) -> dict:
    """Generate a Gemini comparative synthesis contrasting 2–4 topics cleanly."""
    started = time.perf_counter()
    lang: Literal["tr", "en"] = "tr" if language == "tr" else "en"
    raw_result = run.get("result") or {}
    data = raw_result.get("data") or {}
    raw_topics = data.get("topics")
    if isinstance(raw_topics, list) and len(raw_topics) >= 2:
        topics = [str(t)[:120] for t in raw_topics[:4]]
    else:
        topics = [
            str(data.get("topic_a") or "Topic A")[:120],
            str(data.get("topic_b") or "Topic B")[:120],
        ]
    topic_a = topics[0]
    topic_b = topics[1]

    base = {
        "mode": "compare_brief",
        "language": lang,
        "topics": topics,
        "topic_a": topic_a,
        "topic_b": topic_b,
    }

    def _timing(llm_ms: int = 0) -> dict:
        return {"llm_ms": llm_ms, "total_ms": max(0, int(round((time.perf_counter() - started) * 1000)))}

    if provider_error is not None:
        model_name = getattr(provider, "model", None)
        return {
            **base,
            "ai_status": "provider_error",
            "model_used": model_name,
            "ai_error": provider_error.public(model=model_name),
            "brief": None,
            "timing_ms": _timing(),
        }

    if provider is None:
        return {
            **base,
            "ai_status": "key_missing",
            "model_used": None,
            "ai_error": None,
            "brief": None,
            "timing_ms": _timing(),
        }

    sides = data.get("sides") if isinstance(data.get("sides"), list) else []
    per_side_limit = 6 if len(topics) <= 2 else 4
    sample_excerpts_by_slot: dict[str, list[dict]] = {}
    if sides:
        for side in sides:
            if isinstance(side, dict) and side.get("slot"):
                slot = str(side["slot"])
                sample_excerpts_by_slot[slot] = _select_diverse_excerpts(side.get("excerpts") or [], limit=per_side_limit)
    else:
        side_a = data.get("side_a") if isinstance(data.get("side_a"), dict) else {}
        side_b = data.get("side_b") if isinstance(data.get("side_b"), dict) else {}
        disc_a = side_a.get("discourse") if isinstance(side_a.get("discourse"), dict) else {}
        disc_b = side_b.get("discourse") if isinstance(side_b.get("discourse"), dict) else {}
        sample_excerpts_by_slot["A"] = _select_diverse_excerpts(disc_a.get("excerpts") or [], limit=6)
        sample_excerpts_by_slot["B"] = _select_diverse_excerpts(disc_b.get("excerpts") or [], limit=6)

    llm_input = {
        "topics": topics,
        "topic_a": topic_a,
        "topic_b": topic_b,
        "window": f"{data.get('start') or ''} to {data.get('end') or ''}",
        "geo": data.get("geo") or "worldwide",
        "study_language": data.get("language") or lang,
        "kpi_matrix": data.get("kpi_matrix") or {},
        "hissiyat_diff": data.get("hissiyat_diff") or [],
        "theme_diff": data.get("theme_diff") or {},
        "sample_excerpts_by_slot": sample_excerpts_by_slot,
    }

    payload_sig = hashlib.sha256(
        json.dumps(
            {
                "topics": [t.casefold() for t in topics],
                "window": llm_input["window"],
                "geo": llm_input["geo"],
                "kpi_matrix": llm_input["kpi_matrix"],
                "hissiyat_diff": llm_input["hissiyat_diff"],
            },
            sort_keys=True,
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()[:16]
    cache_key = (
        tuple(t.casefold() for t in topics),
        llm_input["window"],
        str(llm_input["geo"]),
        lang,
        payload_sig,
        _provider_cache_tag(provider),
    )
    now = time.monotonic()
    with _COMPARE_CACHE_LOCK:
        cached_entry = _COMPARE_BRIEF_CACHE.get(cache_key)
        if cached_entry is not None and now < cached_entry[0]:
            cached_out = dict(cached_entry[1])
            cached_out["cached"] = True
            cached_out["timing_ms"] = _timing(0)
            return cached_out

    llm_start = time.perf_counter()
    try:
        raw = call_provider_analyze(provider, _compare_brief_prompt(lang, topics), llm_input, tier="synthesis")
        llm_ms = max(0, int(round((time.perf_counter() - llm_start) * 1000)))
    except AnalystError as error:
        llm_ms = max(0, int(round((time.perf_counter() - llm_start) * 1000)))
        return {
            **base,
            "ai_status": "provider_error",
            "model_used": provider.model,
            "ai_error": error.public(model=provider.model),
            "brief": None,
            "timing_ms": _timing(llm_ms),
        }
    except Exception as error:
        llm_ms = max(0, int(round((time.perf_counter() - llm_start) * 1000)))
        secret = provider._secret() if hasattr(provider, "_secret") else None
        fallback = AnalystError("gemini_unavailable", 502, detail=sanitize_detail(f"{type(error).__name__}: {error}", secret))
        return {
            **base,
            "ai_status": "provider_error",
            "model_used": provider.model,
            "ai_error": fallback.public(model=provider.model),
            "brief": None,
            "timing_ms": _timing(llm_ms),
        }

    headline = _normalize_punctuation(_sanitize_monolingual_prose(scrub_pii(str(raw.get("headline") or "")), lang))[:240]
    summary = _normalize_punctuation(_sanitize_monolingual_prose(scrub_pii(str(raw.get("summary") or "")), lang))[:1200]
    bullets = [
        _normalize_punctuation(_sanitize_monolingual_prose(scrub_pii(str(item)), lang))[:220]
        for item in (raw.get("contrast_bullets") or [])
        if isinstance(item, str) and item.strip()
    ][:4]
    caveat = _normalize_punctuation(_sanitize_monolingual_prose(scrub_pii(str(raw.get("caveat") or "")), lang))[:400]

    if not summary:
        return {
            **base,
            "ai_status": "provider_error",
            "model_used": provider.model,
            "ai_error": {
                "code": "gemini_invalid_output",
                "http_status": 200,
                "detail": "Empty comparative summary.",
                "model": provider.model,
            },
            "brief": None,
            "timing_ms": _timing(llm_ms),
        }

    default_caveat = (
        "Bu karşılaştırma kamuya açık seçili örneklem ve göreli ilgi serilerine dayanır; genel nüfusu temsil etmez ve nedensellik kanıtlamaz."
        if lang == "tr"
        else "This comparison reflects public open-platform samples and relative attention series; it is not population-representative and does not prove causation."
    )
    result = {
        **base,
        "ai_status": "verified",
        "model_used": provider.model,
        "ai_error": None,
        "brief": {
            "headline": headline or " vs. ".join(topics),
            "summary": summary,
            "contrast_bullets": bullets,
            "caveat": caveat or default_caveat,
        },
        "cached": False,
        "timing_ms": _timing(llm_ms),
    }
    store_ts = time.monotonic()
    with _COMPARE_CACHE_LOCK:
        if len(_COMPARE_BRIEF_CACHE) >= COMPARE_BRIEF_CACHE_MAX_ENTRIES:
            expired = [k for k, (exp, _) in _COMPARE_BRIEF_CACHE.items() if store_ts >= exp]
            for k in expired:
                _COMPARE_BRIEF_CACHE.pop(k, None)
            if len(_COMPARE_BRIEF_CACHE) >= COMPARE_BRIEF_CACHE_MAX_ENTRIES:
                oldest = min(_COMPARE_BRIEF_CACHE.items(), key=lambda pair: pair[1][0])[0]
                _COMPARE_BRIEF_CACHE.pop(oldest, None)
        _COMPARE_BRIEF_CACHE[cache_key] = (store_ts + COMPARE_BRIEF_CACHE_TTL_SECONDS, dict(result))
    return result
