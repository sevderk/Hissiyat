"""Milestone 11 unit tests — Yearly Pulse & 2026 Year in Review engine & routes."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.monthly_pulse import (
    PulseAnnualBriefInput,
    PulseExplainInput,
    available_pulse_periods,
    build_monthly_pulse,
    clear_pulse_caches,
    explain_pulse_topic,
    generate_annual_pulse_brief,
    is_noise_wiki_article,
    resolve_period_bounds,
)
from app.core.config import Settings
from app.core.research_workspace import WORKSPACE_PROTOCOL
from app.main import create_app


LOCAL_HEADERS = {"X-Hissiyat-Local-Research": "1"}


class _FakeProvider:
    model = "gemini-2.5-flash"

    def __init__(self, payload: dict):
        self.payload = payload
        self.calls = 0

    def analyze(self, prompt: str, data: dict) -> dict:
        self.calls += 1
        return dict(self.payload)


def _fake_annual_reader(call_counts: dict[str, int]):
    """Deterministic Wikimedia Top + MediaWiki extracts + Pageviews responder for a full 12-month year."""
    def reader(url: str):
        call_counts["total"] = call_counts.get("total", 0) + 1
        if "/metrics/pageviews/top/" in url:
            call_counts["top"] = call_counts.get("top", 0) + 1
            # Extract month from URL: .../all-access/2026/03/all-days or .../2026/12/15
            parts = url.split("/all-access/")[1].split("/")
            month_num = int(parts[1])
            articles = [
                # Noise & NSFW that MUST be excluded from BOTH Top 10 and monthly_timeline
                {"article": "Anasayfa", "views": 9_000_000},
                {"article": "Porno_film", "views": 4_000_000},
                {"article": "2026_ölümleri", "views": 3_000_000},
                {"article": "Türkiye_illeri_listesi", "views": 2_000_000},
                {"article": "İstanbul", "views": 1_800_000},
                # Persistent topic present across all months (12/12)
                {"article": "Yapay_zekâ", "views": 400_000 + month_num * 10_000},
                # Multi-month wave (months 3..6)
                {"article": "COP31", "views": 650_000 if 3 <= month_num <= 6 else 0},
                # Single-month sharp leader in each month so every month has a clear champion
                {"article": f"Ay_{month_num:02d}_Gündemi", "views": 900_000 if month_num != 5 else 250_000},
            ]
            if month_num == 5:
                articles.append({"article": "Arda_Güler", "views": 1_250_000})
            elif month_num in (6, 11):
                articles.append({"article": "Arda_Güler", "views": 300_000})
            # Drop zero-view placeholders
            articles = [a for a in articles if a["views"] > 0]
            return {"items": [{"articles": articles}]}

        if "action=query" in url and "prop=extracts" in url:
            # Parse requested titles from query string
            from urllib.parse import parse_qs, urlparse
            qs = parse_qs(urlparse(url).query)
            titles = (qs.get("titles") or [""])[0].split("|")
            pages = []
            for t in titles:
                if not t:
                    continue
                if "Porno" in t:
                    pages.append({"title": t, "extract": "Yetişkin erotik film içeriği.", "terms": {"description": ["adult film"]}})
                elif "Arda" in t:
                    pages.append({"title": t, "extract": "Arda Güler, Türk millî futbolcudur.", "terms": {"description": ["Türk futbolcu"]}})
                elif "COP31" in t:
                    pages.append({"title": t, "extract": "COP31, Birleşmiş Milletler iklim zirvesidir.", "terms": {"description": ["iklim zirvesi"]}})
                elif "Yapay" in t:
                    pages.append({"title": t, "extract": "Yapay zekâ, yazılım ve bilgisayar bilimi alanıdır.", "terms": {"description": ["teknoloji"]}})
                else:
                    pages.append({"title": t, "extract": f"{t} hakkında güncel ansiklopedi özeti.", "terms": {"description": ["gündem"]}})
            return {"query": {"pages": pages}}

        if "/metrics/pageviews/per-article/" in url:
            return {
                "items": [
                    {"timestamp": "2026051000", "views": 1500},
                    {"timestamp": "2026051500", "views": 9800},
                    {"timestamp": "2026052000", "views": 2100},
                ]
            }
        return {}

    return reader


def test_available_periods_and_annual_bounds():
    ref = date(2026, 12, 15)
    periods = available_pulse_periods(today=ref)
    ids = [p["id"] for p in periods]
    assert "last30" in ids
    assert "year-2026" in ids
    assert "year-2025" in ids
    assert all(p["granularity"] in ("monthly", "yearly") for p in periods)
    y26 = next(p for p in periods if p["id"] == "year-2026")
    assert y26["granularity"] == "yearly"
    assert y26["label_tr"] == "2026 Yıllık Özet"

    start, end, tr_lbl, en_lbl = resolve_period_bounds("year-2026", today=ref)
    assert start == "2026-01-01"
    assert end == "2026-12-15"
    assert tr_lbl == "2026 Yıllık Özet"
    assert en_lbl == "Year 2026"

    start25, end25, _, _ = resolve_period_bounds("year-2025", today=ref)
    assert start25 == "2025-01-01"
    assert end25 == "2025-12-31"

    assert is_noise_wiki_article("Türkiye_illeri_listesi")
    assert is_noise_wiki_article("2026_ölümleri")
    assert is_noise_wiki_article("wiki.phtml")
    assert is_noise_wiki_article("index.php")
    assert is_noise_wiki_article("Neatsville,_Kentucky")


def test_annual_pulse_aggregation_timeline_persistence_and_caching():
    clear_pulse_caches()
    counts: dict[str, int] = {}
    reader = _fake_annual_reader(counts)
    ref = date(2026, 12, 15)

    board = build_monthly_pulse(
        region="TR",
        period="year-2026",
        locale="tr",
        json_reader=reader,
        today=ref,
    )
    assert board["granularity"] == "yearly"
    assert board["cached"] is False
    assert board["headline_stats"]["months_covered"] == 12
    assert board["headline_stats"]["months_covered_label_tr"] == "Oca–Ara 2026"
    assert board["headline_stats"]["months_covered_label_en"] == "Jan–Dec 2026"

    # 12-month timeline must have 12 clean entries with zero noise/NSFW leaks
    timeline = board["monthly_timeline"]
    assert len(timeline) == 12
    for entry in timeline:
        assert entry["topic"] not in {"Anasayfa", "Porno film", "2026 ölümleri", "Türkiye illeri listesi", "İstanbul"}
    may_leader = next(m for m in timeline if m["month_key"] == "2026-05")
    assert may_leader["topic"] == "Arda Güler"

    # Top 10 annual topics check
    topics = board["topics"]
    assert len(topics) >= 5
    titles = [t["topic"] for t in topics]
    assert "Anasayfa" not in titles
    assert "Porno film" not in titles
    assert "İstanbul" not in titles

    ai_topic = next(t for t in topics if t["topic"] == "Yapay zekâ")
    assert ai_topic["months_active"] == 12
    assert ai_topic["persistence_tier"] == "sustained"
    assert ai_topic["persistence_label_tr"] == "Kalıcı Gündem"
    assert len(ai_topic["sparkline"]) == 12
    assert len(ai_topic["sparkline_dates"]) == 12
    assert ai_topic["sparkline_dates"][0] == "2026-01"
    assert ai_topic["sparkline_dates"][-1] == "2026-12"

    cop = next(t for t in topics if t["topic"] == "COP31")
    assert cop["months_active"] == 4
    assert cop["persistence_tier"] == "multi_month"
    assert cop["persistence_label_tr"] == "Dönemsel Dalga"

    assert board["headline_stats"]["most_persistent_topic"]["topic"] == "Yapay zekâ"
    assert board["headline_stats"]["most_persistent_topic"]["months_active"] == 12

    # Second call hits 15-min board cache with zero extra network calls
    top_calls_before = counts["top"]
    board_cached = build_monthly_pulse(
        region="TR",
        period="year-2026",
        locale="tr",
        json_reader=reader,
        today=ref,
    )
    assert board_cached["cached"] is True
    assert counts["top"] == top_calls_before

    # Switching to EN locale on TR edition triggers langlinks + cross-edition extracts cleanly
    board_en = build_monthly_pulse(
        region="TR",
        period="year-2026",
        locale="en",
        json_reader=reader,
        today=ref,
    )
    assert board_en["cached"] is False
    assert counts["top"] == top_calls_before


def test_annual_pulse_cross_language_langlinks_global_tr():
    """Verify region=global (en.wikipedia) + locale=tr resolves langlinks and Turkish extracts cleanly."""
    clear_pulse_caches()

    def reader(url: str):
        if "/metrics/pageviews/top/" in url:
            return {"items": [{"articles": [{"article": "2026_FIFA_World_Cup", "views": 1_500_000}]}]}
        if "prop=langlinks" in url:
            return {
                "query": {
                    "pages": [{
                        "title": "2026 FIFA World Cup",
                        "langlinks": [{"lang": "tr", "title": "2026 FIFA Dünya Kupası"}],
                    }]
                }
            }
        if "tr.wikipedia.org/w/api.php" in url:
            return {
                "query": {
                    "pages": [{
                        "title": "2026 FIFA Dünya Kupası",
                        "extract": "2026 FIFA Dünya Kupası, Kuzey Amerika'da düzenlenen uluslararası futbol turnuvasıdır.",
                        "terms": {"description": ["futbol turnuvası"]},
                    }]
                }
            }
        if "en.wikipedia.org/w/api.php" in url:
            return {
                "query": {
                    "pages": [{
                        "title": "2026 FIFA World Cup",
                        "extract": "The 2026 FIFA World Cup is an international football tournament.",
                        "terms": {"description": ["football tournament"]},
                    }]
                }
            }
        return {}

    board = build_monthly_pulse(
        region="global",
        period="year-2026",
        locale="tr",
        json_reader=reader,
        today=date(2026, 12, 15),
    )
    assert board["granularity"] == "yearly"
    assert len(board["topics"]) == 1
    assert "Kuzey Amerika" in board["topics"][0]["summary"]


def test_annual_explain_uses_focused_window_around_peak_date():
    clear_pulse_caches()
    seen_news_windows: list[int] = []
    seen_curve_urls: list[str] = []

    def fake_news(topic: str, target_date: str, *, language: str, geography, window_days: int):
        seen_news_windows.append(window_days)
        return [{
            "title": "Arda Güler May breakout headline",
            "publisher": "Sports Daily",
            "published_date": "2026-05-15",
            "url": "https://example.org/arda-may",
            "snippet": "Standout match in May.",
        }]

    def fake_reader(url: str):
        if "/per-article/" in url:
            seen_curve_urls.append(url)
            return {
                "items": [
                    {"timestamp": "2026050200", "views": 600},
                    {"timestamp": "2026051500", "views": 8400},
                    {"timestamp": "2026052800", "views": 900},
                ]
            }
        if "prop=extracts%7Clinks" in url or "prop=extracts|links" in url:
            return {"query": {"pages": [{"title": "Arda Güler", "extract": "Türk futbolcu.", "links": [{"title": "Real Madrid"}]}]}}
        if "prop=extracts" in url:
            return {"query": {"pages": [{"title": "Real Madrid", "extract": "İspanyol futbol kulübü."}]}}
        return {}

    res = explain_pulse_topic(
        PulseExplainInput(
            topic="Arda Güler",
            wiki_article="Arda Güler",
            region="TR",
            period="year-2026",
            locale="tr",
            peak_date="2026-05-15",
        ),
        provider=None,
        json_reader=fake_reader,
        news_fetcher=fake_news,
        today=date(2026, 12, 15),
    )
    assert seen_news_windows == [14]
    assert res["period"] == "year-2026"
    # Ripple curve URL must query the focused 30-day window around May 15 (20260430..20260530), NOT full year
    assert seen_curve_urls
    assert "/2026043000/2026053000" in seen_curve_urls[0]


def test_annual_brief_verified_cached_and_fallback():
    clear_pulse_caches()
    sample_topics = [
        {"rank": 1, "topic": "Yapay zekâ", "category_label_tr": "Teknoloji & AI", "summary": "Yapay zekâ modelleri ve düzenlemeleri.", "views_total": 5_400_000, "months_active": 12, "months_covered": 12, "peak_month": "2026-11", "peak_date": "2026-11-15", "peak_month_label_tr": "Kas 2026"},
        {"rank": 2, "topic": "Arda Güler", "category_label_tr": "Spor", "summary": "Türk millî futbolcu.", "views_total": 1_850_000, "months_active": 3, "months_covered": 12, "peak_month": "2026-05", "peak_date": "2026-05-15", "peak_month_label_tr": "May 2026"},
    ]
    sample_timeline = [
        {"month_key": "2026-01", "month_label_tr": "Ocak 2026", "topic": "Yapay zekâ", "views_total": 450_000},
        {"month_key": "2026-05", "month_label_tr": "Mayıs 2026", "topic": "Arda Güler", "views_total": 1_250_000},
    ]

    rss_calls: list[tuple[str, str]] = []

    def fake_news(topic: str, target_date: str, *, language: str, geography, window_days: int):
        rss_calls.append((topic, target_date))
        return [{
            "title": f"{topic} 2026 kritik gelişmesi",
            "publisher": "Reuters" if "Yapay" in topic else "AA Spor",
            "published_date": target_date,
            "url": f"https://example.org/{len(rss_calls)}",
            "snippet": f"{topic} hakkında tarihli haber özeti.",
        }]

    # 1. Deterministic evidence-grounded fallback when Gemini key is absent
    payload = PulseAnnualBriefInput(
        region="TR",
        period="year-2026",
        locale="tr",
        top_topics=sample_topics,
        monthly_timeline=sample_timeline,
    )
    fallback = generate_annual_pulse_brief(payload, provider=None, news_fetcher=fake_news, today=date(2026, 12, 15))
    assert fallback["ai_status"] == "key_missing"
    assert fallback["cached"] is False
    assert len(fallback["evidence_cards"]) == 2
    assert fallback["evidence_cards"][0]["id"] == "E1"
    assert "[E1]" in fallback["summary"]
    assert len(fallback["key_arcs"]) >= 2
    assert all(":" in arc for arc in fallback["key_arcs"])

    # 2. Verified Gemini synthesis + [E1..En] citation preservation + invalid [E99] stripping + 30-min cache
    clear_pulse_caches()
    seen_llm_payload: list[dict] = []

    class _CapturingProvider(_FakeProvider):
        def analyze(self, prompt: str, data: dict) -> dict:
            seen_llm_payload.append(data)
            return super().analyze(prompt, data)

    provider = _CapturingProvider({
        "headline": "2026 Türkiye Gündemi: Yapay Zekâ Düzenlemeleri ve Spor Başarıları",
        "summary": "Kasım ayında yapay zekâ düzenlemeleri gündemi belirledi [E1]. Mayıs ayında Arda Güler'in performansı spor tartışmalarını öne taşıdı [E2] [E99].",
        "key_arcs": [
            "Teknoloji Düzenlemeleri: Yapay zekâ gelişmeleri yıl boyu tartışıldı [E1].",
            "Spor Zirvesi: Arda Güler Mayıs ayındaki performansıyla gündeme oturdu [E2] [E88].",
        ],
        "caveat": "Tarihli haber ve okuma örtüşmesi mutlak nedensellik kanıtlamaz.",
    })
    verified = generate_annual_pulse_brief(payload, provider=provider, news_fetcher=fake_news, today=date(2026, 12, 15))
    assert verified["ai_status"] == "verified"
    assert verified["model_used"] == "gemini-2.5-flash"
    assert verified["cached"] is False
    assert provider.calls == 1
    assert len(verified["evidence_cards"]) == 2
    assert "[E1]" in verified["summary"] and "[E2]" in verified["summary"]
    assert "[E99]" not in verified["summary"]
    assert all("[E88]" not in arc for arc in verified["key_arcs"])
    # Raw view counts must NOT be sent to the LLM payload so it explains events instead of parroting views
    assert seen_llm_payload and "views_total" not in seen_llm_payload[0]["top_topics"][0]
    assert len(seen_llm_payload[0]["dated_evidence"]) == 2

    cached = generate_annual_pulse_brief(payload, provider=provider, news_fetcher=fake_news, today=date(2026, 12, 15))
    assert cached["cached"] is True
    assert provider.calls == 1


def test_annual_pulse_api_routes_and_protocol_v17(tmp_path: Path):
    clear_pulse_caches()
    app = create_app(Settings(_env_file=None, environment="development", local_research="1", gemini_api_key=None, nlp_engine="lexical"))
    client = TestClient(app, base_url="http://127.0.0.1:8066", client=("127.0.0.1", 50000))

    cap = client.get("/api/v1/local/workspace/capabilities", headers=LOCAL_HEADERS)
    assert cap.status_code == 200
    assert cap.json()["workspace_protocol"] == WORKSPACE_PROTOCOL == "research-workspace-v17"

    counts: dict[str, int] = {}
    with patch("app.core.monthly_pulse.read_json", side_effect=_fake_annual_reader(counts)):
        resp = client.get(
            "/api/v1/local/workspace/pulse?region=TR&period=year-2026&locale=tr",
            headers=LOCAL_HEADERS,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["granularity"] == "yearly"
        assert len(body["monthly_timeline"]) >= 1
        assert len(body["topics"]) >= 1

    with patch("app.core.monthly_pulse.fetch_google_news_rss", return_value=[{
        "title": "2026 kritik gündem başlığı",
        "publisher": "Reuters",
        "published_date": "2026-05-15",
        "url": "https://example.org/ev1",
        "snippet": "Tarihli özet.",
    }]):
        brief_resp = client.post(
            "/api/v1/local/workspace/pulse/annual-brief",
            headers=LOCAL_HEADERS,
            json={
                "region": "TR",
                "period": "year-2026",
                "locale": "tr",
                "top_topics": body["topics"][:5],
                "monthly_timeline": body["monthly_timeline"][:6],
            },
        )
    assert brief_resp.status_code == 200
    brief_data = brief_resp.json()
    assert brief_data["year"] == 2026
    assert brief_data["summary"]
    assert isinstance(brief_data.get("evidence_cards"), list) and len(brief_data["evidence_cards"]) >= 1

    # Invalid non-annual period rejected cleanly with 400
    bad = client.post(
        "/api/v1/local/workspace/pulse/annual-brief",
        headers=LOCAL_HEADERS,
        json={"region": "TR", "period": "last30", "locale": "tr"},
    )
    assert bad.status_code == 400
