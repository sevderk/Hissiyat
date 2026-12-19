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


def test_calibrated_discourse_filters_promo_obituary_profanity_and_quality_over_quantity(monkeypatch):
    from io import BytesIO
    import json
    from urllib.error import HTTPError
    from unittest.mock import MagicMock
    from pydantic import SecretStr

    import app.core.event_analyst as event_analyst
    import app.core.hybrid_nlp as hn
    from app.core.live_discourse import (
        collect_live_discourse,
        contains_profanity_or_vulgarity,
        is_news_or_ticker_post,
        is_spam_or_ad_post,
    )
    from app.core.monthly_pulse import TranslateExcerptsInput, translate_excerpts_batch

    # 1. Balanced viewing review, pre-watch excitement, overdelivered praise, and Turkish quoted-speech boycott
    balanced_review = (
        "I saw Avengers Doomsday last night. If you like Marvel films, you will probably like this. "
        "If you do not like Marvel films, you probably won't."
    )
    dims_balanced = classify_hissiyat_dimensions(balanced_review)
    assert "concern_critique" not in dims_balanced
    assert "experience" in dims_balanced

    prewatch = "Time to watch AVENGERS DOOMSDAY! Not a critic... I will let ya know my honest opinions in 3 hrs!"
    assert "concern_critique" not in classify_hissiyat_dimensions(prewatch)

    overdelivered = (
        "My takeaway from the month is that Grand Theft Auto VI overdelivered on expectations, "
        "which led to record November spending across consoles."
    )
    dims_gta = classify_hissiyat_dimensions(overdelivered)
    assert "concern_critique" not in dims_gta
    assert "positive_support" in dims_gta

    tr_boycott = "Sleepy almıyoruz diye Bingo da almayın, 'Akp ile ülke 50 yıl ileri gitti' diye laf etmişti."
    dims_boycott = classify_hissiyat_dimensions(tr_boycott)
    assert "concern_critique" in dims_boycott
    assert "positive_support" not in dims_boycott

    # 2. Pre-LLM Livestream / Self-Promotion / Giveaway Filter (NEVER need_question!)
    for promo in (
        "🚨LIVE! How do you get to 100% in Grand Theft Auto VI? Join us!",
        "Join me Thursday at 6 PM on the PixelQuest channel for Just Chatting and GTA VI!",
        "Canlı yayındayız! GTA VI oynuyoruz, kanala abone olun!",
        "Opening 3 art commissions this weekend, check out my stream on Twitch!",
    ):
        assert is_spam_or_ad_post(promo, promo) is True, f"Promo leaked: {promo}"

    # 3. Standalone Turkish & English Obituary / Wire Notice Filter
    for obit in (
        "Usta tiyatro sanatçısı 83 yaşında vefat etti.",
        "Ünlü gazeteci tedavi gördüğü hastanede hayatını kaybetti.",
        "Veteran filmmaker John Doe dies at age 83 in Los Angeles.",
        "Legendary composer passed away at 91.",
    ):
        assert is_news_or_ticker_post(obit, obit) is True, f"Obituary leaked: {obit}"

    # 4. Compound Profanity Coverage
    for profane in (
        "That new CGI scene looks like smeared dogshit honestly.",
        "Absolute bullshit shitshow from the studio again.",
        "What a motherfucking disaster of a release.",
    ):
        assert contains_profanity_or_vulgarity(profane) is True, f"Compound profanity leaked: {profane}"

    # 5. Qwen2.5 structured schema: off_topic_mention excluded from BOTH profile AND excerpts,
    #    and low-confidence personal_opinion is NEVER padded into curated displayed cards!
    clear_discourse_cache()
    monkeypatch.setattr(hn, "probe_gpu_environment", lambda force_refresh=False: (True, "NVIDIA GeForce RTX 3060 Laptop GPU"))

    def _structured_mock_qwen(batch):
        out = []
        for text in batch:
            low = text.lower()
            if "ace combat 8" in low:
                out.append({"post_type": "off_topic_mention", "primary_dimension": "neutral", "confidence": "high"})
            elif "overdelivered" in low:
                out.append({"post_type": "personal_opinion", "primary_dimension": "positive_support", "confidence": "high"})
            elif "last night" in low:
                out.append({"post_type": "personal_opinion", "primary_dimension": "experience", "confidence": "medium"})
            else:
                out.append({"post_type": "personal_opinion", "primary_dimension": "neutral", "confidence": "low"})
        return out

    hn.set_test_neural_scorer(_structured_mock_qwen)
    try:
        def _fake_bsky(_ep, _prm):
            return {
                "posts": [
                    {
                        "uri": f"at://did:plc:{'a' * 24}/app.bsky.feed.post/1",
                        "author": {"handle": "gamer1.bsky.social", "displayName": "Gamer1"},
                        "record": {
                            "$type": "app.bsky.feed.post",
                            "text": overdelivered,
                            "createdAt": "2026-12-10T10:00:00Z",
                            "langs": ["en"],
                        },
                    },
                    {
                        "uri": f"at://did:plc:{'b' * 24}/app.bsky.feed.post/2",
                        "author": {"handle": "gamer2.bsky.social", "displayName": "Gamer2"},
                        "record": {
                            "$type": "app.bsky.feed.post",
                            "text": "I played Grand Theft Auto VI last night. If you like open world games you will probably like this.",
                            "createdAt": "2026-12-10T10:05:00Z",
                            "langs": ["en"],
                        },
                    },
                    {
                        "uri": f"at://did:plc:{'c' * 24}/app.bsky.feed.post/3",
                        "author": {"handle": "gamer3.bsky.social", "displayName": "Gamer3"},
                        "record": {
                            "$type": "app.bsky.feed.post",
                            "text": "Even though I already knew The Game Awards 2026 was a sweep for Grand Theft Auto VI, I'm still sad Ace Combat 8 didn't win Best Sound Design.",
                            "createdAt": "2026-12-10T10:10:00Z",
                            "langs": ["en"],
                        },
                    },
                    {
                        "uri": f"at://did:plc:{'d' * 24}/app.bsky.feed.post/4",
                        "author": {"handle": "gamer4.bsky.social", "displayName": "Gamer4"},
                        "record": {
                            "$type": "app.bsky.feed.post",
                            "text": "Grand Theft Auto VI is definitely a video game that exists in 2026 somehow.",
                            "createdAt": "2026-12-10T10:15:00Z",
                            "langs": ["en"],
                        },
                    },
                    {
                        "uri": f"at://did:plc:{'e' * 24}/app.bsky.feed.post/5",
                        "author": {"handle": "streamer.bsky.social", "displayName": "Streamer"},
                        "record": {
                            "$type": "app.bsky.feed.post",
                            "text": "🚨LIVE! How do you get to 100% in Grand Theft Auto VI? Join us!",
                            "createdAt": "2026-12-10T10:20:00Z",
                            "langs": ["en"],
                        },
                    },
                ]
            }

        disc = collect_live_discourse(
            "Grand Theft Auto VI",
            "en",
            ["bluesky"],
            fetchers={"bluesky": _fake_bsky},
            nlp_engine="auto",
            configured_nlp_mode="hybrid_gpu",
            without_model_mode=False,
        )
        # Promo excluded pre-LLM (excluded_news_bots=1); Ace Combat 8 off-topic excluded by Qwen (excluded_neural_news=1)
        assert disc["filtering_funnel"]["excluded_news_bots"] == 1
        assert disc["filtering_funnel"]["excluded_neural_news"] == 1
        assert disc["sample_size"] == 3
        # Profile must have ZERO concern_critique (Ace Combat 8 was excluded!)
        by_dim = {d["id"]: d["count"] for d in disc["hissiyat_profile"]["dimensions"]}
        assert by_dim["concern_critique"] == 0
        assert by_dim["positive_support"] == 1
        assert by_dim["experience"] == 1
        # Quality-over-quantity gate: ONLY the 2 high/medium-confidence personal voices appear (low-confidence dropped!)
        assert len(disc["excerpts"]) == 2
        assert all("ace combat" not in ex["excerpt"].lower() for ex in disc["excerpts"])
        assert all("video game that exists" not in ex["excerpt"].lower() for ex in disc["excerpts"])
    finally:
        hn.set_test_neural_scorer(None)

    # 6. Gemini HTTP 429 cascade resilience (advances through static Flash cascade when ListModels fails
    #    + skips freshly-429'd model via 60s cooldown) AND 30-min RAM translation cache!
    event_analyst.clear_gemini_model_cache()
    clear_pulse_caches()
    monkeypatch.setattr(event_analyst, "RATE_LIMIT_BACKOFF_SECONDS", 0.0)
    called_urls: list[str] = []

    class _FakeResp:
        status = 200

        def __init__(self, payload: bytes):
            self._payload = payload

        def read(self, _n: int = -1) -> bytes:
            return self._payload

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

    def _fake_opener(*_handlers):
        opener = MagicMock()

        def _open(req, timeout=None):
            called_urls.append(req.full_url)
            if "/v1beta/models?pageSize=" in req.full_url:
                err = json.dumps({"error": {"status": "RESOURCE_EXHAUSTED", "message": "ListModels 429"}}).encode("utf-8")
                raise HTTPError(req.full_url, 429, "Too Many Requests", {}, BytesIO(err))
            if "gemini-3.5-flash-lite:generateContent" in req.full_url:
                err = json.dumps({"error": {"status": "RESOURCE_EXHAUSTED", "message": "Quota exceeded"}}).encode("utf-8")
                raise HTTPError(req.full_url, 429, "Too Many Requests", {}, BytesIO(err))
            if "gemini-helium:generateContent" in req.full_url:
                err = json.dumps({"error": {"status": "NOT_FOUND", "message": "Model not found"}}).encode("utf-8")
                raise HTTPError(req.full_url, 404, "Not Found", {}, BytesIO(err))
            if "gemini-3.6-flash:generateContent" in req.full_url:
                body = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps({"translations": ["Merhaba dünya"]})}]}}]}
                return _FakeResp(json.dumps(body).encode("utf-8"))
            raise AssertionError(f"Unexpected Gemini call: {req.full_url}")

        opener.open.side_effect = _open
        return opener

    monkeypatch.setattr(event_analyst, "build_opener", _fake_opener)
    provider = event_analyst.GeminiEventAnalystProvider(SecretStr("test-429-cascade-key"), model="gemini-3.8-flash")
    t1 = translate_excerpts_batch(TranslateExcerptsInput(texts=["Hello world"], target_locale="tr"), provider=provider)
    assert t1["ai_status"] == "verified"
    assert t1["model_used"] == "gemini-3.6-flash"
    assert t1["translations"] == ["Merhaba dünya"]
    assert t1["cached"] is False
    # 2nd identical translation hits 30-min RAM cache directly with zero extra Gemini calls!
    calls_before = len(called_urls)
    t2 = translate_excerpts_batch(TranslateExcerptsInput(texts=["Hello world"], target_locale="tr"), provider=provider)
    assert t2["cached"] is True
    assert t2["translations"] == ["Merhaba dünya"]
    assert len(called_urls) == calls_before


def test_ui_locale_aligns_collective_summary_for_english_topics_on_turkish_ui(monkeypatch):
    from app.core.research_workspace import DiscourseScope
    from app.core.unified_study import _default_discourse_runner

    clear_discourse_cache()
    # 1. LiveCompareScope forwards ui_locale="tr" to child Unified360Scopes while keeping topic scraping language="en"
    cmp_scope = LiveCompareScope(
        topics=["ChatGPT", "Gemini", "Claude"],
        language="en",
        ui_locale="tr",
        geo="worldwide",
        window="30d",
    )
    children = cmp_scope.child_scopes()
    assert len(children) == 3
    assert all(child.language == "en" and child.ui_locale == "tr" for child in children)

    # 2. DiscourseScope accepts optional ui_locale="tr" alongside language="en"
    disc_scope = DiscourseScope(
        source="discourse",
        query="Avengers: Doomsday",
        language="en",
        ui_locale="tr",
        sources=["bluesky"],
    )
    assert disc_scope.language == "en"
    assert disc_scope.ui_locale == "tr"

    # 3. _default_discourse_runner keeps collect_live_discourse on language="en" while generating Turkish
    #    deterministic fallback AND Turkish Gemini prompt when ui_locale="tr"!
    captured: dict = {}

    def _fake_collect(query, language, sources, **_kw):
        captured["scrape_language"] = language
        return {
            "query": query,
            "language": language,
            "sources_requested": list(sources),
            "sources_active": ["bluesky"],
            "sample_size": 2,
            "source_counts": {"bluesky": 2},
            "source_status": {"bluesky": {"status": "ok", "count": 2}},
            "filtering_funnel": {
                "raw_fetched": 4,
                "excluded_irrelevant": 1,
                "excluded_news_bots": 1,
                "excluded_neural_news": 0,
                "human_sample_n": 2,
            },
            "hissiyat_profile": {
                "total_analyzed": 2,
                "multi_label": True,
                "unclassified_count": 0,
                "dimensions": [
                    {"id": "positive_support", "count": 2, "share_percent": 100.0},
                    {"id": "concern_critique", "count": 0, "share_percent": 0.0},
                    {"id": "need_question", "count": 0, "share_percent": 0.0},
                    {"id": "experience", "count": 0, "share_percent": 0.0},
                ],
            },
            "theme_method": "tfidf_nmf",
            "themes": [{"id": "t1", "label": "doomsday · cast", "size": 2, "share_percent": 100.0, "keywords": ["doomsday", "cast"]}],
            "top_keywords": [{"term": "doomsday", "doc_count": 2}],
            "excerpts": [
                {"id": "P1", "source": "bluesky", "published_at": "2026-12-10T10:00:00+00:00", "dimensions": ["positive_support"], "excerpt": "Really excited for Avengers Doomsday cast reveal!"},
                {"id": "P2", "source": "bluesky", "published_at": "2026-12-10T11:00:00+00:00", "dimensions": ["positive_support"], "excerpt": "Avengers Doomsday trailer looked awesome on the big screen."},
            ],
            "excerpts_stripped_on_save": False,
            "caveat": "Not a poll.",
            "collected_at": "2026-12-10T12:00:00+00:00",
        }

    monkeypatch.setattr("app.core.unified_study.collect_live_discourse", _fake_collect)
    u360_scope = Unified360Scope(
        topic="Avengers: Doomsday",
        language="en",
        ui_locale="tr",
        geo="worldwide",
        window="30d",
    )

    # Deterministic fallback (provider=None) MUST render in Turkish when ui_locale="tr"!
    fallback_res = _default_discourse_runner(u360_scope, provider=None)
    assert captured["scrape_language"] == "en"
    assert fallback_res["status"] == "ok"
    fb_summary = fallback_res["data"]["collective_summary"]
    assert "öne çıkıyor" in fb_summary["headline"]
    assert "insan yorumunda" in fb_summary["summary"]

    # Gemini provider MUST receive the Turkish system prompt when ui_locale="tr"!
    captured_prompts: list[str] = []

    class _LocaleSpyProvider:
        model = "gemini-2.5-flash"

        def analyze(self, prompt: str, _payload: dict) -> dict:
            captured_prompts.append(prompt)
            return {
                "headline": "Oyuncu kadrosu ve fragman heyecan yaratıyor",
                "summary": "İzleyiciler Avengers: Doomsday fragmanını ve kadro tercihlerini olumlu karşılıyor.",
                "key_tensions": ["Övgü Odağı: Kadro ve görsel atmosfer beğeniliyor."],
                "caveat": "Bu özet sınırlı örnekleme dayanır.",
            }

    clear_discourse_cache()
    ai_res = _default_discourse_runner(u360_scope, provider=_LocaleSpyProvider())
    assert ai_res["data"]["collective_summary"]["ai_status"] == "verified"
    assert "Veri Gazeteciliği Editörüsün" in captured_prompts[0]


