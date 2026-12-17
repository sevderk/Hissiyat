"""Platform-wide architectural unification & SSOT consistency regression tests."""

from datetime import date, timedelta

import pytest

from app.core.expression_signals import classify_hissiyat_dimensions
from app.core.live_compare import LiveCompareScope, run_live_compare_study
from app.core.live_discourse import (
    clear_discourse_cache,
    enrich_discourse_with_semantic_curation,
)
from app.core.monthly_pulse import PulseStreamInput, clear_pulse_caches, stream_pulse_discourse
from app.core.pii_scrub import scrub_pii
from app.core.research import ResearchRequest
from app.core.research_workspace import OfficialScope
from app.core.unified_study import Unified360Scope, run_unified_360


class _SemanticStubProvider:
    name = "gemini"
    model = "gemini-2.5-flash"

    def __init__(self):
        self.calls: list[dict] = []

    def analyze(self, _prompt: str, payload: dict) -> dict:
        self.calls.append(payload)
        return {
            "headline": "İzleyiciler fragmandaki tempo ve görsel seçimleri eleştiriyor",
            "summary": "Yorumlarda filmin beklentiyi karşılamadığına dair sert eleştiriler öne çıkıyor. Bazı izleyiciler ise yapımın tartışma yaratma biçimini yakından izlediğini belirtiyor.",
            "key_tensions": [
                "Eleştiri Odağı: Beklentiyi karşılamayan sahneler ve abartı tepkisi.",
                "Gözlem Ekseni: Piyasa ve gişe hareketlerinin yakından takibi.",
            ],
            "caveat": "Bu özet açık platformlardaki sınırlı insan yorumuna dayanır.",
            "curated_voices": [
                {"index": 0, "dimension": "concern_critique"},
                {"index": 1, "dimension": "neutral"},
            ],
        }


def test_offline_lexical_fallback_avoids_rhetorical_need_and_negated_praise_leaks():
    # Avengers: Doomsday live regressions — rhetorical "i need" and negated "(it's not a good movie)"
    sarcastic_critique = "i need everyone to watch Avengers Doomsday not because it's a good movie (it's not) just so we can laugh"
    dims_a = classify_hissiyat_dimensions(sarcastic_critique)
    assert "need_question" not in dims_a
    assert "positive_support" not in dims_a
    assert "concern_critique" in dims_a

    casual_remark = "Okay maybe I need to start following these prediction markets more closely this week."
    dims_b = classify_hissiyat_dimensions(casual_remark)
    assert "need_question" not in dims_b

    negated_tr = "Açıkçası bu film hiç iyi değil, beklentimi karşılamadı ve beğenmedim."
    dims_c = classify_hissiyat_dimensions(negated_tr)
    assert "positive_support" not in dims_c
    assert "concern_critique" in dims_c

    # Genuine explicit question/help requests MUST still work
    assert "need_question" in classify_hissiyat_dimensions("Need advice on which ticket tier is best for IMAX?")
    assert "need_question" in classify_hissiyat_dimensions("İstanbul'da hangi salonda IMAX izlenir, tavsiye arıyorum?")


def test_general_bare_shortlink_scrubber_strips_domains_without_harming_prose():
    raw = (
        "Check my review on boxd.it/hPy1RN and share.google/abc123XYZ plus t.co/77ab and nyti.ms/4xyZ9! "
        "Keep decimals like 3.14/2, ratios 10/10, and prose like and/or or e.g./notes untouched."
    )
    cleaned = scrub_pii(raw)
    for bad in ("boxd.it", "hPy1RN", "share.google", "abc123XYZ", "t.co/77ab", "nyti.ms"):
        assert bad not in cleaned, f"Shortlink leaked: {bad} in {cleaned!r}"
    for safe in ("3.14/2", "10/10", "and/or"):
        assert safe in cleaned, f"Safe prose damaged: {safe} in {cleaned!r}"


def test_ssot_semantic_curation_unifies_all_four_discourse_surfaces():
    clear_discourse_cache()
    clear_pulse_caches()
    provider = _SemanticStubProvider()

    sample_discourse = {
        "query": "Avengers: Doomsday",
        "language": "en",
        "sources_requested": ["bluesky"],
        "sources_active": ["bluesky"],
        "sample_size": 3,
        "source_counts": {"bluesky": 3},
        "source_status": {"bluesky": {"status": "ok", "count": 3}},
        "filtering_funnel": {
            "raw_fetched": 12,
            "excluded_irrelevant": 4,
            "excluded_news_bots": 5,
            "excluded_neural_news": 0,
            "human_sample_n": 3,
        },
        "hissiyat_profile": {
            "total_analyzed": 3,
            "multi_label": True,
            "unclassified_count": 0,
            "dimensions": [
                {"id": "need_question", "count": 2, "share_percent": 66.7},
                {"id": "positive_support", "count": 1, "share_percent": 33.3},
                {"id": "concern_critique", "count": 0, "share_percent": 0.0},
                {"id": "experience", "count": 0, "share_percent": 0.0},
            ],
        },
        "theme_method": "tfidf_nmf",
        "themes": [{"id": "t1", "label": "doomsday · trailer", "size": 3, "share_percent": 100.0, "keywords": ["doomsday", "trailer"]}],
        "top_keywords": [{"term": "doomsday", "doc_count": 3}],
        "excerpts": [
            {
                "id": "P1",
                "source": "bluesky",
                "published_at": "2026-12-10T10:00:00+00:00",
                "dimensions": ["need_question", "positive_support"],  # Noisy preliminary tags!
                "excerpt": "i need everyone to watch Avengers Doomsday not because it's a good movie (it's not).",
            },
            {
                "id": "P2",
                "source": "bluesky",
                "published_at": "2026-12-10T11:00:00+00:00",
                "dimensions": ["need_question"],  # Noisy preliminary tag!
                "excerpt": "Okay maybe I need to start following these movie box-office markets more closely.",
            },
            {
                "id": "P3",
                "source": "bluesky",
                "published_at": "2026-12-10T12:00:00+00:00",
                "dimensions": ["concern_critique"],
                "excerpt": "This fucking bullshit trailer is complete garbage.",
            },
        ],
        "excerpts_stripped_on_save": False,
        "caveat": "Not a poll.",
        "collected_at": "2026-12-10T12:05:00+00:00",
    }

    # 1. Direct SSOT enrichment replaces noisy tags, hides profanity, and populates collective_summary
    enriched = enrich_discourse_with_semantic_curation(sample_discourse, ui_locale="tr", provider=provider, max_curated=8)
    assert enriched["semantic_curated"] is True
    assert enriched["hidden_low_quality_or_profane"] == 1
    assert enriched["collective_summary"]["ai_status"] == "verified"
    assert len(enriched["excerpts"]) == 2
    assert enriched["excerpts"][0]["dimensions"] == ["concern_critique"]
    assert enriched["excerpts"][1]["dimensions"] == []
    # Preliminary `dimensions` MUST NOT be passed into candidate_excerpts to prevent LLM anchoring!
    assert "dimensions" not in provider.calls[0]["candidate_excerpts"][0]

    # 2. Gündem Nabzı (stream_pulse_discourse) delegates cleanly to SSOT
    pulse_out = stream_pulse_discourse(
        PulseStreamInput(topic="Avengers: Doomsday", language="en", locale="tr", limit=5),
        without_model_mode=True,
        provider=provider,
        discourse_collector=lambda *_a, **_kw: sample_discourse,
    )
    assert pulse_out["semantic_curated"] is True
    assert pulse_out["collective_summary"]["ai_status"] == "verified"
    assert pulse_out["excerpts"][0]["dimensions"] == ["concern_critique"]
    assert "provenance" not in pulse_out["excerpts"][0]

    # 3. 360° Topic Study (run_unified_360) delegates cleanly to SSOT
    end = date(2026, 12, 10)
    start = end - timedelta(days=14)
    u360 = run_unified_360(
        Unified360Scope(
            topic="Avengers: Doomsday",
            language="en",
            geo="worldwide",
            window="custom",
            start=start.isoformat(),
            end=end.isoformat(),
        ),
        wiki_runner=lambda _s: {"status": "empty", "data": None, "error": None, "auto_resolved": False},
        trends_runner=lambda _s: {"status": "not_configured", "data": None, "error": None},
        discourse_runner=lambda _s: {"status": "ok", "data": enrich_discourse_with_semantic_curation(sample_discourse, ui_locale="en", provider=provider), "error": None},
        provider=provider,
    )
    assert u360["discourse"]["semantic_curated"] is True
    assert u360["discourse"]["collective_summary"]["ai_status"] == "verified"
    assert u360["discourse"]["excerpts"][0]["dimensions"] == ["concern_critique"]

    # 4. Canlı Karşılaştırma (run_live_compare_study) carries collective_summary onto every side!
    cmp_out = run_live_compare_study(
        LiveCompareScope(
            topic_a="Avengers: Doomsday",
            topic_b="The Odyssey (2026 film)",
            language="en",
            geo="worldwide",
            window="custom",
            start=start.isoformat(),
            end=end.isoformat(),
        ),
        side_runner=lambda _s: u360,
        provider=provider,
    )
    assert len(cmp_out["sides"]) == 2
    assert cmp_out["sides"][0]["collective_summary"]["ai_status"] == "verified"
    assert cmp_out["sides"][0]["semantic_curated"] is True

    # 5. Sparse curated voices flag triggers honestly when < 2 clean voices exist
    sparse_sample = {**sample_discourse, "sample_size": 1, "excerpts": sample_discourse["excerpts"][:1]}
    sparse_out = enrich_discourse_with_semantic_curation(sparse_sample, ui_locale="en", provider=None)
    assert sparse_out["sparse_curated_voices"] is True


def test_trends_colon_and_parenthetical_normalization_across_official_and_request_scopes():
    # OfficialScope normalizes colons & parentheticals cleanly
    scope = OfficialScope(
        source="trends",
        term="Avengers: Doomsday",
        geography="TR",
        start="2026-09",
        end="2026-10",
    )
    provider_req = scope.provider_scope()
    assert provider_req.query == "Avengers Doomsday"

    # ResearchRequest accepts colons & parentheticals while still rejecting commas & Freebase MIDs!
    valid_req = ResearchRequest(
        source="google_trends",
        mode="topic",
        query="The Odyssey (2026 film)",
        start_date="2026-09-01",
        end_date="2026-10-01",
        geography="TR",
    )
    assert valid_req.query == "The Odyssey (2026 film)"

    with pytest.raises(ValueError):
        ResearchRequest(
            source="google_trends",
            mode="topic",
            query="career,education",
            start_date="2026-09-01",
            end_date="2026-10-01",
            geography="TR",
        )
    with pytest.raises(ValueError):
        ResearchRequest(
            source="google_trends",
            mode="topic",
            query="/m/example",
            start_date="2026-09-01",
            end_date="2026-10-01",
            geography="TR",
        )
