"""Milestone 10 unit tests: Monthly Pulse & Rewind Studio, Ripple Concepts, Live Stream & Protocol v16."""

from __future__ import annotations

from datetime import date

from fastapi.testclient import TestClient

from app.core.config import Settings
import app.core.monthly_pulse as mp_mod
from app.core.monthly_pulse import (
    PULSE_STREAM_NEURAL_CAP,
    PulseExplainInput,
    PulseStreamInput,
    build_monthly_pulse,
    classify_pulse_category,
    clear_pulse_caches,
    explain_pulse_topic,
    is_noise_wiki_article,
    stream_pulse_discourse,
)
from app.main import create_app


def _make_daily_items(views: list[int], start_day: int = 1) -> dict:
    return {
        "items": [
            {"timestamp": f"202611{start_day + i:02d}00", "views": v}
            for i, v in enumerate(views)
        ]
    }


def test_wikimedia_top_noise_filter_tr_and_en():
    # Must exclude boilerplate, namespaces, calendar dates, death lists, adult/bot spam
    for noisy in (
        "Main_Page",
        "Ana_Sayfa",
        "Special:Search",
        "Özel:Ara",
        "Portal:Current_events",
        "Wikipedia:About",
        "File:Logo.png",
        "Deaths_in_2026",
        "2026_ölümleri",
        "December_10",
        "10_Aralık",
        "2026",
        "YouTube",
        "Google",
        "Pornhub",
        "XHamster",
        "XXX",
        "List_of_highest-grossing_films",
        "-",
    ):
        assert is_noise_wiki_article(noisy) is True, f"Expected noise article to be excluded: {noisy}"

    # Must keep genuine cultural, tech, policy, sports, and media topics
    for valid in (
        "COP31",
        "Grand_Theft_Auto_VI",
        "ChatGPT",
        "Arda_Güler",
        "Spotify_Wrapped",
        "Nintendo_Switch_2",
        "Dune:_Part_Three",
        "Enflasyon",
    ):
        assert is_noise_wiki_article(valid) is False, f"Expected valid topic to pass noise filter: {valid}"


def test_monthly_pulse_regional_routing_wrapped_stats_and_ttl_cache():
    clear_pulse_caches()
    calls: list[str] = []

    def _fake_reader(url: str) -> dict:
        calls.append(url)
        if "/metrics/pageviews/top/tr.wikipedia/" in url:
            return {
                "items": [{
                    "articles": [
                        {"article": "Ana_Sayfa", "views": 9_000_000},
                        {"article": "Özel:Ara", "views": 1_500_000},
                        {"article": "2026_ölümleri", "views": 800_000},
                        {"article": "COP31", "views": 420_000},
                        {"article": "Arda_Güler", "views": 380_000},
                        {"article": "ChatGPT", "views": 260_000},
                    ]
                }]
            }
        if "tr.wikipedia.org/w/api.php" in url:
            return {
                "query": {
                    "pages": [
                        {"title": "COP31", "extract": "Birleşmiş Milletler iklim zirvesi.", "terms": {"description": ["iklim zirvesi"]}, "pageprops": {}},
                        {"title": "Arda Güler", "extract": "Türk millî futbolcu.", "terms": {"description": ["futbolcu"]}, "pageprops": {}},
                        {"title": "ChatGPT", "extract": "OpenAI tarafından geliştirilen yapay zekâ sohbet robotu.", "terms": {"description": ["yapay zekâ"]}, "pageprops": {}},
                    ]
                }
            }
        if "per-article/tr.wikipedia/" in url:
            if "COP31" in url:
                return _make_daily_items([10_000, 12_000, 15_000, 95_000, 40_000, 20_000])
            if "Arda" in url:
                return _make_daily_items([30_000, 35_000, 40_000, 55_000, 50_000, 45_000])
            return _make_daily_items([20_000, 22_000, 25_000, 30_000, 28_000, 26_000])
        return {}

    res = build_monthly_pulse(
        region="TR",
        period="2026-11",
        locale="tr",
        json_reader=_fake_reader,
        today=date(2026, 12, 10),
    )
    assert res["region"] == "TR"
    assert res["wiki_edition"] == "tr"
    assert res["period_label_tr"] == "Kasım 2026"
    assert res["cached"] is False
    titles = [t["topic"] for t in res["topics"]]
    assert set(titles) == {"COP31", "Arda Güler", "ChatGPT"}
    assert "Ana Sayfa" not in titles
    assert "2026 ölümleri" not in titles

    # Fastest rising must identify COP31 (huge surge ratio on day 4)
    assert res["headline_stats"]["fastest_rising"]["topic"] == "COP31"
    assert res["headline_stats"]["total_views"] > 0
    assert len(res["headline_stats"]["category_mix"]) >= 2
    assert classify_pulse_category("ChatGPT", "artificial intelligence chatbot") == "tech_ai"

    # Second call hits 15-min in-RAM TTL cache with zero extra HTTP fetches!
    count_before = len(calls)
    res2 = build_monthly_pulse(
        region="TR",
        period="2026-11",
        locale="tr",
        json_reader=_fake_reader,
        today=date(2026, 12, 10),
    )
    assert res2["cached"] is True
    assert len(calls) == count_before


def test_pulse_explain_evidence_gated_and_verified_ripple_concepts():
    clear_pulse_caches()

    def _fake_news(query, target_date, **_kw):
        return [
            {
                "source_type": "google_news",
                "publisher": "Reuters",
                "published_date": "2026-11-14",
                "title": "COP31 Antalya summit opens with major Renewable Energy pledges",
                "url": "https://example.com/e1",
                "snippet": "Delegates in Antalya discussed Paris Agreement targets.",
            },
            {
                "source_type": "google_news",
                "publisher": "AP News",
                "published_date": "2026-11-15",
                "title": "Paris Agreement carbon finance debate accelerates at COP31",
                "url": "https://example.com/e2",
                "snippet": "Climate finance negotiations.",
            },
        ]

    def _fake_reader(url: str) -> dict:
        if "w/api.php" in url:
            return {
                "query": {
                    "pages": [{
                        "title": "COP31",
                        "extract": "COP31 is the 2026 United Nations Climate Change Conference in Antalya.",
                        "links": [
                            {"title": "Paris Agreement"},
                            {"title": "Antalya"},
                            {"title": "Renewable energy"},
                            {"title": "Main_Page"},
                        ],
                    }]
                }
            }
        if "Paris_Agreement" in url:
            return _make_daily_items([5_000, 6_000, 28_000, 22_000, 12_000], start_day=12)
        if "Antalya" in url:
            return _make_daily_items([8_000, 9_000, 24_000, 18_000, 11_000], start_day=12)
        if "Renewable_energy" in url:
            return _make_daily_items([4_000, 4_500, 9_000, 8_000, 6_000], start_day=12)
        return {}

    class _MockGemini:
        model = "gemini-2.5-flash"

        def analyze(self, _prompt, _payload):
            # Include both valid [E1] and hallucinated [E99] to verify claim-gate citation stripping!
            return {
                "why_spiked": "Interest in COP31 surged as the Antalya climate summit opened with renewable pledges [E1] [E99].",
                "ripple_explanations": {
                    "Paris Agreement": "As COP31 attention rose, readership for Paris Agreement climbed synchronously [E2].",
                    "Antalya": "Host-city coverage drove parallel readership growth for Antalya [E1].",
                },
                "caveat": "Temporal co-movement does not prove absolute causation.",
            }

    payload = PulseExplainInput(
        topic="COP31",
        wiki_article="COP31",
        region="global",
        period="2026-11",
        locale="en",
        peak_date="2026-11-14",
    )
    res = explain_pulse_topic(
        payload,
        provider=_MockGemini(),
        json_reader=_fake_reader,
        news_fetcher=_fake_news,
        today=date(2026, 12, 10),
    )
    assert res["ai_status"] == "verified"
    assert "[E1]" in res["why_spiked"]
    assert "[E99]" not in res["why_spiked"]
    assert len(res["evidence_cards"]) == 2
    ripple_names = {r["concept"] for r in res["ripple_concepts"]}
    assert "Paris Agreement" in ripple_names
    assert "Antalya" in ripple_names
    pa = next(r for r in res["ripple_concepts"] if r["concept"] == "Paris Agreement")
    assert pa["timing_relation"] == "simultaneous"
    assert pa["views_total"] > 0

    # Cached reuse on identical call
    res_cached = explain_pulse_topic(
        payload,
        provider=_MockGemini(),
        json_reader=_fake_reader,
        news_fetcher=_fake_news,
        today=date(2026, 12, 10),
    )
    assert res_cached["cached"] is True


def test_pulse_stream_ram_only_and_api_endpoints_protocol_v16(monkeypatch):
    clear_pulse_caches()
    captured_caps: list[int | None] = []

    def _fake_collector(query, language, sources, **kwargs):
        captured_caps.append(kwargs.get("max_neural_segments"))
        return {
            "query": query,
            "language": language,
            "sample_size": 2,
            "sources_active": ["bluesky"],
            "hissiyat_profile": {
                "total_analyzed": 2,
                "multi_label": True,
                "unclassified_count": 0,
                "neutral_informational_count": 0,
                "neutral_informational_percent": 0.0,
                "dimensions": [{"id": "positive_support", "count": 2, "share_percent": 100.0}],
            },
            "filtering_funnel": {
                "raw_fetched": 18,
                "excluded_irrelevant": 6,
                "excluded_news_bots": 8,
                "excluded_neural_news": 2,
                "human_sample_n": 2,
            },
            "nlp_telemetry": {"engine": "lexical_v1", "gpu_accelerated": False},
            "excerpts": [
                {"id": "P1", "source": "bluesky", "published_at": "2026-12-09T10:00:00+00:00", "dimensions": ["positive_support"], "provenance": "lexical", "excerpt": "Really excited to see COP31 outcomes."},
                {"id": "P2", "source": "mastodon", "published_at": "2026-12-09T11:00:00+00:00", "dimensions": ["need_question"], "provenance": "lexical", "excerpt": "How will clean energy targets be tracked?"},
            ],
            "collected_at": "2026-12-10T00:00:00+00:00",
        }

    out = stream_pulse_discourse(
        PulseStreamInput(topic="COP31", language="en", limit=12),
        without_model_mode=True,
        discourse_collector=_fake_collector,
    )
    assert captured_caps == [PULSE_STREAM_NEURAL_CAP]
    assert out["privacy_mode"] == "ram_only"
    assert out["filtering_funnel"]["human_sample_n"] == 2
    assert len(out["excerpts"]) == 2
    assert "provenance" not in out["excerpts"][0]

    # Verify HTTP API endpoints + protocol v16
    import app.api.v1.research_workspace as rw_mod

    monkeypatch.setattr(
        rw_mod,
        "build_monthly_pulse",
        lambda **kw: {
            "region": kw["region"],
            "region_label_tr": "Türkiye",
            "region_label_en": "Turkey",
            "wiki_edition": "tr",
            "wiki_source_label_tr": "Türkçe Vikipedi",
            "wiki_source_label_en": "Turkish Wikipedia",
            "geo": "TR",
            "period": kw["period"],
            "period_label_tr": "Son 30 Gün",
            "period_label_en": "Last 30 Days",
            "start": "2026-11-10",
            "end": "2026-12-09",
            "available_periods": [{"id": "last30", "label_tr": "Son 30 Gün", "label_en": "Last 30 Days"}],
            "topics": [],
            "headline_stats": {"top_topic": None, "fastest_rising": None, "total_views": 0, "topic_count": 0, "category_mix": []},
            "trends_enriched": False,
            "cached": False,
            "generated_at": "2026-12-10T00:00:00+00:00",
        },
    )
    monkeypatch.setattr(rw_mod, "stream_pulse_discourse", lambda payload, **_kw: out)
    monkeypatch.setattr(
        rw_mod,
        "explain_pulse_topic",
        lambda payload, **_kw: {
            "topic": payload.topic,
            "wiki_article": payload.topic,
            "region": payload.region,
            "period": payload.period,
            "locale": payload.locale,
            "peak_date": "2026-12-08",
            "ai_status": "key_missing",
            "model_used": None,
            "ai_error": None,
            "why_spiked": "Dated fallback.",
            "ripple_concepts": [],
            "evidence_cards": [],
            "caveat": "Non-causation.",
            "cached": False,
        },
    )

    app = create_app(Settings(_env_file=None, environment="development", local_research="1", gemini_api_key=None, nlp_engine="lexical"))
    client = TestClient(app, base_url="http://127.0.0.1:8066", client=("127.0.0.1", 50000))
    headers = {"X-Hissiyat-Local-Research": "1"}

    caps = client.get("/api/v1/local/workspace/capabilities", headers=headers)
    assert caps.status_code == 200
    assert caps.json()["workspace_protocol"] == "research-workspace-v17"

    board = client.get("/api/v1/local/workspace/pulse?region=TR&period=last30&locale=tr", headers=headers)
    assert board.status_code == 200
    assert board.json()["region"] == "TR"

    bad_region = client.get("/api/v1/local/workspace/pulse?region=XX", headers=headers)
    assert bad_region.status_code == 400

    expl = client.post(
        "/api/v1/local/workspace/pulse/explain",
        headers=headers,
        json={"topic": "COP31", "region": "TR", "period": "last30", "locale": "tr"},
    )
    assert expl.status_code == 200
    assert expl.json()["topic"] == "COP31"

    st = client.post(
        "/api/v1/local/workspace/pulse/stream",
        headers=headers,
        json={"topic": "COP31", "language": "en", "locale": "tr", "limit": 5},
    )
    assert st.status_code == 200
    assert st.json()["privacy_mode"] == "ram_only"


def test_m10_polish_anasayfa_block_locale_descriptions_trends_fusion_and_smart_ripples():
    """Verify all 5 M10 polish upgrades: Anasayfa block, 100% locale summaries, Trends fusion, smart ripples, collective summary."""
    from pydantic import SecretStr

    clear_pulse_caches()

    # 1. Unconditional boilerplate block (single-word Anasayfa, Vikipedi, Accueil, Hauptseite, Wikipédia) + culture_media fix
    for boilerplate in ("Anasayfa", "Ana Sayfa", "Ana_Sayfa", "Vikipedi", "Hauptseite", "Accueil", "Wikipédia", "Wikipedia"):
        assert is_noise_wiki_article(boilerplate) is True, f"Boilerplate leaked: {boilerplate}"
    assert classify_pulse_category("Ramayana: Part 1", "upcoming Indian epic action drama") == "culture_media"

    # Never cut mid-word or at abbreviations like (d. / Jr.
    long_line = "Jensen Huang is a Taiwanese-American business executive who is one of the world's most influential semiconductor pioneers and co-founder of Nvidia."
    trimmed = mp_mod._trim_clean(long_line, 86)
    assert not trimmed.endswith("mo")
    assert trimmed.endswith((".", "…"))
    tr_bio = "Robert Douglas Thomas Pattinson (d. 13 Mayıs 1986, Londra), İngiliz oyuncu, model ve yapımcıdır. Alacakaranlık ve The Batman filmleriyle tanınır."
    tr_trimmed = mp_mod._trim_clean(tr_bio, 110)
    assert not tr_trimmed.endswith("d.")
    assert "İngiliz oyuncu" in tr_trimmed

    # 2. 100% Locale-matched descriptions (region=global -> en.wikipedia, locale=tr -> tr.wikipedia langlink + Gemini batch fallback)
    #    + Wikipedia + Google Trends dual-source fusion!
    def _fake_reader(url: str) -> dict:
        if "/metrics/pageviews/top/en.wikipedia/" in url:
            return {
                "items": [{
                    "articles": [
                        {"article": "Main_Page", "views": 9_000_000},
                        {"article": "Jensen_Huang", "views": 500_000},
                        {"article": "Ramayana:_Part_1", "views": 420_000},
                    ]
                }]
            }
        if "en.wikipedia.org/w/api.php" in url and "prop=langlinks" in url:
            return {
                "query": {
                    "pages": [
                        {"title": "Jensen Huang", "langlinks": [{"lang": "tr", "title": "Jensen Huang"}]},
                        {"title": "Ramayana: Part 1"},
                    ]
                }
            }
        if "en.wikipedia.org/w/api.php" in url:
            return {
                "query": {
                    "pages": [
                        {"title": "Jensen Huang", "extract": "Jensen Huang is the CEO of Nvidia.", "terms": {"description": ["American CEO"]}, "pageprops": {}},
                        {"title": "Ramayana: Part 1", "extract": "Ramayana: Part 1 is an upcoming Indian epic film.", "terms": {"description": ["upcoming film"]}, "pageprops": {}},
                    ]
                }
            }
        if "tr.wikipedia.org/w/api.php" in url:
            return {
                "query": {
                    "pages": [
                        {"title": "Jensen Huang", "extract": "Jensen Huang, Nvidia şirketinin kurucu ortağı ve CEO'sudur.", "terms": {"description": ["CEO"]}, "pageprops": {}},
                    ]
                }
            }
        if "per-article/en.wikipedia/" in url:
            if "Jensen" in url:
                return _make_daily_items([40_000, 45_000, 50_000, 120_000, 90_000, 75_000])
            return _make_daily_items([30_000, 32_000, 35_000, 150_000, 80_000, 55_000])
        return {}

    def _fake_trends(terms, geo, _start_m, _end_m, _key):
        return {
            "series": [
                {
                    "term": "Jensen Huang",
                    "points": [
                        {"date": "2026-11-01", "status": "observed", "value": 30},
                        {"date": "2026-11-05", "status": "observed", "value": 45},
                        {"date": "2026-11-10", "status": "observed", "value": 88},
                        {"date": "2026-11-15", "status": "observed", "value": 92},
                    ],
                },
                {
                    "term": "Ramayana: Part 1",
                    "points": [
                        {"date": "2026-11-01", "status": "observed", "value": 15},
                        {"date": "2026-11-05", "status": "observed", "value": 20},
                        {"date": "2026-11-10", "status": "observed", "value": 64},
                        {"date": "2026-11-15", "status": "observed", "value": 58},
                    ],
                },
            ]
        }

    class _MockTranslator:
        model = "gemini-2.5-flash"

        def analyze(self, _prompt, _payload):
            return {
                "translations": {
                    "Ramayana: Part 1": "Ramayana: Part 1, yaklaşan Hint yapımı epik sinema filmidir."
                }
            }

    board = build_monthly_pulse(
        region="global",
        period="2026-11",
        locale="tr",
        trends_key=SecretStr("test-dummy-key"),
        provider=_MockTranslator(),
        json_reader=_fake_reader,
        trends_runner=_fake_trends,
        today=date(2026, 12, 10),
    )
    assert board["trends_enriched"] is True
    assert board["headline_stats"]["trends_matched_count"] == 2
    by_topic = {t["topic"]: t for t in board["topics"]}
    assert "kurucu ortağı" in by_topic["Jensen Huang"]["summary"]
    assert "epik sinema filmidir" in by_topic["Ramayana: Part 1"]["summary"]
    assert by_topic["Ramayana: Part 1"]["category"] == "culture_media"
    assert by_topic["Jensen Huang"]["fusion_score"] > 0
    assert by_topic["Jensen Huang"]["trends_peak"] == 92.0
    assert len(by_topic["Jensen Huang"]["trends_sparkline"]) >= 4

    # 3. Generic biography links (Avukat, Ankara, Türkiye, Lawyer, London) excluded from Ripple concepts
    ripples = mp_mod._discover_ripple_candidates(
        "Bekir Bozdağ",
        [
            {"publisher": "AA", "title": "Bekir Bozdağ TBMM Genel Kurulu ve Anayasa Komisyonu gündemini değerlendirdi", "snippet": "Meclis oturumu"},
        ],
        ["Avukat", "Ankara", "Türkiye", "Siyasetçi", "TBMM", "Anayasa Komisyonu"],
        "Bekir Bozdağ Türk avukat ve siyasetçi.",
    )
    lowered_ripples = {r.lower() for r in ripples}
    for generic in ("avukat", "ankara", "türkiye", "siyasetçi"):
        assert generic not in lowered_ripples
    assert any("tbmm" in r.lower() or "anayasa" in r.lower() for r in ripples)

    # 4. Collective AI summary + top 5 clean voices + profanity shield + batch_size=8 in stream_pulse_discourse
    clear_pulse_caches()
    captured_kwargs: dict = {}

    def _mock_collector(query, language, sources, **kwargs):
        captured_kwargs.update(kwargs)
        return {
            "query": query,
            "language": language,
            "sample_size": 7,
            "sources_active": ["bluesky"],
            "hissiyat_profile": {
                "total_analyzed": 7,
                "multi_label": True,
                "unclassified_count": 1,
                "dimensions": [{"id": "concern_critique", "count": 4, "share_percent": 57.1}],
            },
            "filtering_funnel": {
                "raw_fetched": 25,
                "excluded_irrelevant": 8,
                "excluded_news_bots": 10,
                "excluded_neural_news": 0,
                "hidden_low_quality_or_profane": 1,
                "human_sample_n": 7,
            },
            "themes": [{"id": "theme-1", "label": "meclis · gündem", "size": 4, "share_percent": 57.1, "keywords": ["meclis", "gündem"]}],
            "nlp_telemetry": {"engine": "lexical_v1", "gpu_accelerated": False},
            "excerpts": [
                {"id": f"P{i}", "source": "bluesky", "published_at": f"2026-12-09T1{i}:00:00+00:00", "dimensions": ["concern_critique"], "excerpt": f"Bu parlamento tartışmasının kamuoyundaki etkisini yakından takip ediyorum ve şeffaflık bekliyorum #{i}."}
                for i in range(1, 7)
            ] + [
                {"id": "P99", "source": "bluesky", "published_at": "2026-12-09T19:00:00+00:00", "dimensions": ["concern_critique"], "excerpt": "Bu kararın piçine dönen yorumlar tamamen saçmalık."},
            ],
            "collected_at": "2026-12-10T00:00:00+00:00",
        }

    class _MockCollectiveAi:
        model = "gemini-2.5-flash"

        def analyze(self, _prompt, _payload):
            return {
                "headline": "Meclis tartışmalarında şeffaflık beklentisi öne çıkıyor",
                "summary": "Açık platformlardaki bireysel yorumlarda parlamento gündemine yönelik eleştirel değerlendirmeler baskın görünüyor. Katılımcılar özellikle süreç şeffaflığı ve kurumsal açıklama ihtiyacına dikkat çekiyor. Tartışma genel olarak yapıcı sorgulama ile sert tepkiler arasında şekilleniyor.",
                "key_tensions": ["Şeffaflık beklentisi", "Kurumsal açıklama talebi"],
                "caveat": "Bu özet açık platformlardaki sınırlı örneklemi yansıtır.",
            }

    stream_out = stream_pulse_discourse(
        PulseStreamInput(topic="Bekir Bozdağ", language="tr", locale="tr", limit=5),
        without_model_mode=True,
        provider=_MockCollectiveAi(),
        discourse_collector=_mock_collector,
    )
    assert captured_kwargs["max_neural_segments"] == 12
    assert captured_kwargs["neural_batch_size"] == 8
    assert stream_out["collective_summary"]["ai_status"] == "verified"
    assert "şeffaflı" in stream_out["collective_summary"]["summary"]
    assert len(stream_out["excerpts"]) == 5
    assert stream_out["hidden_low_quality_or_profane"] >= 2
    assert all("piçine" not in ex["excerpt"].lower() for ex in stream_out["excerpts"])


def test_m10_portal_noise_crawler_guard_ripple_threshold_and_batch_translate(monkeypatch):
    """Verify TR/EN portal noise block, single-day crawler guard, ripple min views, and POST /translate-excerpts."""
    from pydantic import SecretStr
    from app.core.monthly_pulse import TranslateExcerptsInput, translate_excerpts_batch

    clear_pulse_caches()

    # 1. Turkish & international top-level portal / root encyclopedia topics unconditionally excluded
    for portal in (
        "Bilim", "Sanat", "Teknoloji", "Coğrafya", "Tarih", "Felsefe", "Toplum",
        "Edebiyat", "Müzik", "Spor", "Din", "Siyaset", "Ekonomi", "Matematik",
        "İstanbul", "Istanbul", "Ankara", "Türkiye", "Science", "Art", "Technology",
        "Geography", "History", "Philosophy", "Society", "London", "Paris", "Berlin",
    ):
        assert is_noise_wiki_article(portal) is True, f"Portal/root topic leaked: {portal}"

    # 2. Single-day crawler/bot spike guard: single-word concept with >85% views on 1 day + flat Trends (<30) excluded
    def _crawler_reader(url: str) -> dict:
        if "/metrics/pageviews/top/tr.wikipedia/" in url:
            return {
                "items": [{
                    "articles": [
                        {"article": "İstanbul", "views": 900_000},
                        {"article": "Bilim", "views": 180_000},
                        {"article": "Sanat", "views": 170_000},
                        {"article": "Teknoloji", "views": 169_000},
                        {"article": "Coğrafya", "views": 165_000},
                        {"article": "Botkavram", "views": 150_000},
                        {"article": "Bekir_Bozdağ", "views": 140_000},
                        {"article": "Regaip_Kandili", "views": 120_000},
                    ]
                }]
            }
        if "tr.wikipedia.org/w/api.php" in url:
            return {
                "query": {
                    "pages": [
                        {"title": "Botkavram", "extract": "Tek gün bot trafiği alan genel başlık.", "terms": {}, "pageprops": {}},
                        {"title": "Bekir Bozdağ", "extract": "Türk siyasetçi ve eski bakan.", "terms": {}, "pageprops": {}},
                        {"title": "Regaip Kandili", "extract": "İslam geleneğinde mübarek gece.", "terms": {}, "pageprops": {}},
                    ]
                }
            }
        if "per-article/tr.wikipedia/" in url:
            if "Botkavram" in url:
                # 95% of 30-day views on a single day -> crawler spike!
                return _make_daily_items([1_000, 1_000, 1_000, 145_000, 1_000, 1_000])
            if "Bekir" in url:
                return _make_daily_items([12_000, 15_000, 22_000, 48_000, 35_000, 28_000])
            return _make_daily_items([10_000, 14_000, 20_000, 42_000, 30_000, 18_000])
        return {}

    def _crawler_trends(terms, _geo, _s, _e, _key):
        return {
            "series": [
                {"term": "Botkavram", "points": [{"date": f"2026-11-0{i}", "status": "observed", "value": 18} for i in range(1, 6)]},
                {"term": "Bekir Bozdağ", "points": [{"date": f"2026-11-0{i}", "status": "observed", "value": v} for i, v in enumerate([20, 30, 88, 72, 55], 1)]},
                {"term": "Regaip Kandili", "points": [{"date": f"2026-11-0{i}", "status": "observed", "value": v} for i, v in enumerate([15, 25, 80, 60, 45], 1)]},
            ]
        }

    board = build_monthly_pulse(
        region="TR",
        period="2026-11",
        locale="tr",
        trends_key=SecretStr("dummy-key"),
        json_reader=_crawler_reader,
        trends_runner=_crawler_trends,
        today=date(2026, 12, 10),
    )
    titles = [t["topic"] for t in board["topics"]]
    assert "İstanbul" not in titles
    assert "Bilim" not in titles
    assert "Botkavram" not in titles
    assert set(titles) == {"Bekir Bozdağ", "Regaip Kandili"}

    # 3. Minimum monthly readership threshold for ripple_concepts (blocks 9-view Vintage / 51-view 1. CFL)
    def _tiny_ripple_news(_q, _d, **_kw):
        return [{
            "source_type": "google_news",
            "publisher": "TechNews",
            "published_date": "2026-11-14",
            "title": "Yapay zeka ve Vintage ile Makine Öğrenmesi gündemde",
            "url": "https://example.com/ai1",
            "snippet": "Makine Öğrenmesi yükselişte.",
        }]

    def _tiny_ripple_reader(url: str) -> dict:
        if "w/api.php" in url:
            return {
                "query": {
                    "pages": [{
                        "title": "Yapay zekâ",
                        "extract": "Yapay zekâ alanı.",
                        "links": [{"title": "Vintage"}, {"title": "Makine öğrenmesi"}],
                    }]
                }
            }
        if "Vintage" in url:
            return _make_daily_items([1, 1, 1, 4, 1, 1])  # total = 9 views (< 300 threshold!)
        if "Makine" in url:
            return _make_daily_items([120, 140, 210, 450, 300, 220])  # total = 1440 views (>= 300!)
        return {}

    expl = explain_pulse_topic(
        PulseExplainInput(topic="Yapay zekâ", wiki_article="Yapay zekâ", region="TR", period="2026-11", locale="tr", peak_date="2026-11-14"),
        json_reader=_tiny_ripple_reader,
        news_fetcher=_tiny_ripple_news,
        today=date(2026, 12, 10),
    )
    ripple_names = {r["concept"] for r in expl["ripple_concepts"]}
    assert "Vintage" not in ripple_names
    assert "Makine öğrenmesi" in ripple_names

    # 4. RAM-only batch excerpt translation + TTL cache + HTTP POST /translate-excerpts endpoint
    clear_pulse_caches()
    calls = {"n": 0}

    class _MockBatchTranslator:
        model = "gemini-2.5-flash"

        def analyze(self, _prompt, payload):
            calls["n"] += 1
            items = payload["items"]
            return {"translations": [f"TR:{item['text']}" for item in items]}

    tr_res = translate_excerpts_batch(
        TranslateExcerptsInput(texts=["Great performance overall.", "I really liked the pacing."], target_locale="tr"),
        provider=_MockBatchTranslator(),
    )
    assert tr_res["ai_status"] == "verified"
    assert tr_res["privacy_mode"] == "ram_only"
    assert tr_res["cached"] is False
    assert len(tr_res["translations"]) == 2
    assert tr_res["translations"][0].startswith("TR:")
    assert calls["n"] == 1

    # Second identical call hits 15-min RAM cache without calling Gemini again
    tr_cached = translate_excerpts_batch(
        TranslateExcerptsInput(texts=["Great performance overall.", "I really liked the pacing."], target_locale="tr"),
        provider=_MockBatchTranslator(),
    )
    assert tr_cached["cached"] is True
    assert calls["n"] == 1

    # Missing key degrades cleanly with HTTP 200 diagnostic
    app = create_app(Settings(_env_file=None, environment="development", local_research="1", gemini_api_key=None, nlp_engine="lexical"))
    client = TestClient(app, base_url="http://127.0.0.1:8066", client=("127.0.0.1", 50000))
    resp = client.post(
        "/api/v1/local/workspace/translate-excerpts",
        headers={"X-Hissiyat-Local-Research": "1"},
        json={"texts": ["Hello world from Bluesky."], "target_locale": "tr"},
    )
    assert resp.status_code == 200
    assert resp.json()["ai_status"] == "key_missing"
    assert resp.json()["privacy_mode"] == "ram_only"


def test_m10_nsfw_shield_politician_category_punctuation_and_gemini_curated_voices():
    """Verify NSFW title+description shield, politician world_news classification, double-comma cleanup, and Gemini curated_voices."""
    from app.core.monthly_pulse import _normalize_punctuation, is_nsfw_or_adult_article

    # 1. Unconditional multilingual NSFW/adult shield (title AND extract/description)
    assert is_nsfw_or_adult_article("Porno film") is True
    assert is_nsfw_or_adult_article("Some Innocent Title", "Sansürsüz cinsel ilişki ve cinsel tatmin amaçlı adult film türüdür.") is True
    assert is_nsfw_or_adult_article("Erotik sinema", "Erotic adult video genre") is True
    assert is_noise_wiki_article("Porno_film") is True
    assert is_nsfw_or_adult_article("Oğuz Kaan Salıcı", "Türk siyasetçi ve siyaset bilimci.") is False

    # 2. Politician classification: "siyaset bilimci" must map to world_news, NOT economy_science!
    assert classify_pulse_category("Oğuz Kaan Salıcı", "Türk siyasetçi ve siyaset bilimci. CHP İstanbul milletvekili.") == "world_news"
    assert classify_pulse_category("Elizabeth Holmes", "American biotechnology entrepreneur convicted of fraud.") != "world_news"

    # 3. Double-comma / double-period punctuation normalization
    assert _normalize_punctuation("Eşzamanlılık nedensellik kanıtlamaz,, yalnızca korelasyon gösterir..") == "Eşzamanlılık nedensellik kanıtlamaz, yalnızca korelasyon gösterir."

    # 4. NSFW article excluded from board even when title looks benign but extract is explicit
    clear_pulse_caches()

    def _nsfw_reader(url: str) -> dict:
        if "/metrics/pageviews/top/tr.wikipedia/" in url:
            return {
                "items": [{
                    "articles": [
                        {"article": "Porno_film", "views": 800_000},
                        {"article": "Gizli_Başlık", "views": 600_000},
                        {"article": "Oğuz_Kaan_Salıcı", "views": 400_000},
                    ]
                }]
            }
        if "tr.wikipedia.org/w/api.php" in url:
            return {
                "query": {
                    "pages": [
                        {"title": "Gizli Başlık", "extract": "Bu kavram cinsel tatmin amaçlı pornografik içerikleri tanımlar.", "terms": {}, "pageprops": {}},
                        {"title": "Oğuz Kaan Salıcı", "extract": "Türk siyasetçi ve siyaset bilimci.", "terms": {}, "pageprops": {}},
                    ]
                }
            }
        if "per-article/tr.wikipedia/" in url:
            return _make_daily_items([20_000, 25_000, 35_000, 80_000, 50_000, 30_000])
        return {}

    board = build_monthly_pulse(region="TR", period="2026-11", locale="tr", json_reader=_nsfw_reader, today=date(2026, 12, 10))
    titles = [t["topic"] for t in board["topics"]]
    assert titles == ["Oğuz Kaan Salıcı"]
    assert board["topics"][0]["category"] == "world_news"

    # 5. Gemini curated_voices verification + sparse fallback inside single /pulse/stream call
    clear_pulse_caches()

    def _mock_stream_collector(query, language, sources, **kwargs):
        return {
            "query": query,
            "language": language,
            "sample_size": 3,
            "sources_active": ["bluesky"],
            "hissiyat_profile": {
                "total_analyzed": 3,
                "multi_label": True,
                "unclassified_count": 1,
                "dimensions": [{"id": "positive_support", "count": 2, "share_percent": 66.7}],
            },
            "filtering_funnel": {
                "raw_fetched": 15,
                "excluded_irrelevant": 4,
                "excluded_news_bots": 8,
                "excluded_neural_news": 0,
                "hidden_low_quality_or_profane": 0,
                "human_sample_n": 3,
            },
            "themes": [],
            "nlp_telemetry": {"engine": "lexical_v1", "gpu_accelerated": False},
            "excerpts": [
                {"id": "P1", "source": "bluesky", "published_at": "2026-12-09T10:00:00+00:00", "dimensions": ["need_question"], "excerpt": "Duyum gibi görünen ama geçen hafta maçı stadyumda izledim, çok iyi refleksleri var."},
                {"id": "P2", "source": "bluesky", "published_at": "2026-12-09T11:00:00+00:00", "dimensions": ["concern_critique"], "excerpt": "Bence bu sezon performansı geçen yıla göre belirgin biçimde yükseldi, tebrik ederim."},
                {"id": "P3", "source": "bluesky", "published_at": "2026-12-09T12:00:00+00:00", "dimensions": [], "excerpt": "Sadece skor tablosunu paylaştım."},
            ],
            "collected_at": "2026-12-10T00:00:00+00:00",
        }

    class _MockCuratorGemini:
        model = "gemini-2.5-flash"

        def analyze(self, _prompt, _payload):
            return {
                "headline": "Performans yükselişi olumlu yankı buluyor",
                "summary": "Bireysel yorumlarda sahadaki performans artışına yönelik beğeni öne çıkıyor. Kullanıcılar son maçlardaki istikrarı olumlu değerlendiriyor. Genel söylem takdir ağırlıklı bir çerçeve sunuyor.",
                "key_tensions": ["İstikrarlı performans beğenisi"],
                "caveat": "Küçük örneklem genel kamuoyunu temsil etmez,, yalnızca açık paylaşımları yansıtır.",
                "curated_voices": [
                    {"index": 1, "dimension": "positive_support"},
                ],
            }

    out = stream_pulse_discourse(
        PulseStreamInput(topic="Berke Özer", language="tr", locale="tr", limit=5),
        without_model_mode=True,
        provider=_MockCuratorGemini(),
        discourse_collector=_mock_stream_collector,
    )
    assert out["collective_summary"]["ai_status"] == "verified"
    assert ",," not in out["collective_summary"]["caveat"]
    assert len(out["excerpts"]) == 1
    assert out["excerpts"][0]["dimensions"] == ["positive_support"]
    assert out["sparse_curated_voices"] is True

    # 6. Gemini curated_voices indecision veto: if Gemini tags pure emotional indecision as need_question, override to neutral []
    clear_pulse_caches()

    class _MockIndecisionGemini:
        model = "gemini-2.5-flash"

        def analyze(self, _prompt, _payload):
            return {
                "headline": "Karışık beklentiler öne çıkıyor",
                "summary": "Kullanıcılar yapım hakkında temkinli ve kararsız bir ton sergiliyor.",
                "key_tensions": ["Beklenti belirsizliği"],
                "caveat": "Sınırlı örneklem.",
                "curated_voices": [{"index": 0, "dimension": "need_question"}],
            }

    indecision_out = stream_pulse_discourse(
        PulseStreamInput(topic="Avengers: Doomsday", language="en", locale="en", limit=5),
        without_model_mode=True,
        provider=_MockIndecisionGemini(),
        discourse_collector=lambda q, lang, srcs, **_kw: {
            "query": q, "language": lang, "sample_size": 1, "sources_active": ["bluesky"],
            "hissiyat_profile": {"total_analyzed": 1, "multi_label": True, "unclassified_count": 1, "dimensions": []},
            "filtering_funnel": {"raw_fetched": 5, "excluded_irrelevant": 2, "excluded_news_bots": 2, "excluded_neural_news": 0, "human_sample_n": 1},
            "themes": [], "nlp_telemetry": {"engine": "lexical_v1", "gpu_accelerated": False},
            "excerpts": [{"id": "P1", "source": "bluesky", "published_at": "2026-12-09T10:00:00+00:00", "dimensions": [], "excerpt": "Still don't know how I feel about avengers doomsday"}],
            "collected_at": "2026-12-10T00:00:00+00:00",
        },
    )
    assert indecision_out["excerpts"][0]["dimensions"] == []




