"""Unit tests for Milestone 4: Unified 360° Topic Study, AI wiring, history filters, and privacy."""

from datetime import UTC, date, datetime, timedelta
import json
import threading
import time

from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings
from app.core.research import ResearchError
from app.core.unified_study import Unified360Scope, _default_wiki_runner, run_unified_360
from app.core.workspace_history import filter_and_sort_history, snapshot, summarize_run_for_compare
from app.main import create_app


def _sample_days(n: int = 20) -> list[str]:
    end = datetime.now(UTC).date() - timedelta(days=2)
    start = end - timedelta(days=n - 1)
    return [(start + timedelta(days=i)).isoformat() for i in range(n)]


def _fake_wiki_data(days: list[str], title: str = "Kimi Antonelli") -> dict:
    points = [
        {"date": d, "value": 9000 if idx == len(days) - 4 else 800 + idx * 10, "status": "observed"}
        for idx, d in enumerate(days)
    ]
    peak_day = days[-4]
    return {
        "source": "wikimedia_analytics",
        "measurement": "article_pageviews",
        "edition": "tr",
        "start": days[0],
        "end": days[-1],
        "access": "all-access",
        "agent": "user",
        "api_url": "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/test",
        "title": title,
        "requested_title": title,
        "page_id": 12345,
        "article_url": "https://tr.wikipedia.org/wiki/Kimi_Antonelli",
        "points": points,
        "summary": {
            "total": sum(p["value"] for p in points),
            "observed_days": len(days),
            "missing_days": 0,
            "peak_views": 9000,
            "peak_day": peak_day,
            "peak_ties": 1,
        },
        "edit_activity": {
            "total_edits": 18,
            "active_days": 5,
            "peak_day": peak_day,
            "peak_edits": 9,
            "mean_daily_edits": 0.9,
            "peak_ratio": 10.0,
            "truncated": False,
            "daily": [{"date": d, "edits": 9 if d == peak_day else 0} for d in days],
        },
    }


def _fake_trends_data(days: list[str], term: str = "Kimi Antonelli") -> dict:
    peak_day = days[-5]  # Leads Wikipedia by 1 day
    points = [
        {"date": d, "value": 95 if d == peak_day else 12 + (idx % 4), "status": "observed"}
        for idx, d in enumerate(days)
    ]
    return {
        "source": "google_trends_research",
        "measurement": "consistently_scaled_search_interest",
        "requested_geography": "TR",
        "geography_label_basis": "requested_region",
        "cadence": "daily",
        "cached": False,
        "series": [{
            "term": term,
            "points": points,
            "summary": {
                "geography": "TR",
                "cadence": "daily",
                "first_period": days[0],
                "last_period": days[-1],
                "direction": "increased",
                "nonzero": len(days),
                "ambiguous_zero": 0,
                "missing": 0,
                "suppressed": 0,
                "peak_period": peak_day,
                "peak_value": 95,
                "peak_ties": 1,
            },
        }],
    }


def _fake_discourse_data(topic: str = "Kimi Antonelli") -> dict:
    return {
        "query": topic,
        "language": "tr",
        "sources_requested": ["bluesky", "mastodon", "lemmy", "hackernews"],
        "sources_active": ["bluesky", "mastodon"],
        "sample_size": 12,
        "editorial_count": 2,
        "editorial_separated": True,
        "source_counts": {"bluesky": 8, "mastodon": 4, "lemmy": 0, "hackernews": 0},
        "source_status": {
            "bluesky": {"status": "ok", "count": 8},
            "mastodon": {"status": "ok", "count": 4},
            "lemmy": {"status": "empty", "count": 0},
            "hackernews": {"status": "empty", "count": 0},
        },
        "talk_page": None,
        "hissiyat_profile": {
            "total_analyzed": 12,
            "multi_label": True,
            "unclassified_count": 4,
            "neutral_informational_count": 4,
            "neutral_informational_percent": 33.3,
            "dimensions": [
                {"id": "need_question", "count": 2, "share_percent": 16.7},
                {"id": "positive_support", "count": 5, "share_percent": 41.7},
                {"id": "concern_critique", "count": 1, "share_percent": 8.3},
                {"id": "experience", "count": 2, "share_percent": 16.7},
            ],
        },
        "theme_method": "nmf",
        "themes": [
            {"id": "theme-1", "label": "şampiyonluk · yarış · podium", "size": 7, "share_percent": 58.3,
             "keywords": ["şampiyonluk", "yarış", "podium"]},
        ],
        "top_keywords": [{"term": "şampiyonluk", "doc_count": 6}],
        "excerpts": [
            {"id": "P1", "source": "bluesky", "published_at": "2026-11-02T10:00:00+00:00",
             "dimensions": ["positive_support"], "excerpt": "PRIVATE_RAW_POST_MUST_BE_STRIPPED_ON_SAVE"},
        ],
        "editorial_excerpts": [
            {"id": "E1", "source": "wikimedia_talk", "published_at": "2026-11-02T11:00:00+00:00",
             "dimensions": [], "excerpt": "PRIVATE_TALK_POST_MUST_BE_STRIPPED_ON_SAVE"},
        ],
        "excerpts_stripped_on_save": False,
        "caveat": "N=12 anonymized convenience sample.",
        "collected_at": "2026-11-26T12:00:00+00:00",
        "cached": False,
    }


def test_unified_360_runs_subcollectors_in_parallel_and_computes_kpis():
    days = _sample_days(20)
    scope = Unified360Scope(topic="Kimi Antonelli", language="tr", geo="TR", window="custom", start=days[0], end=days[-1])
    barrier = threading.Barrier(3, timeout=3.0)
    entered: list[str] = []
    lock = threading.Lock()

    def wiki_runner(_s):
        with lock:
            entered.append("wiki")
        barrier.wait()
        return {"status": "ok", "data": _fake_wiki_data(days), "error": None, "auto_resolved": True}

    def trends_runner(_s):
        with lock:
            entered.append("trends")
        barrier.wait()
        return {"status": "ok", "data": _fake_trends_data(days), "error": None}

    def discourse_runner(_s):
        with lock:
            entered.append("discourse")
        barrier.wait()
        return {"status": "ok", "data": _fake_discourse_data(), "error": None}

    out = run_unified_360(scope, wiki_runner=wiki_runner, trends_runner=trends_runner, discourse_runner=discourse_runner)
    assert set(entered) == {"wiki", "trends", "discourse"}
    assert out["sub_status"]["wiki"]["status"] == "ok"
    assert out["sub_status"]["trends"]["status"] == "ok"
    assert out["sub_status"]["discourse"]["status"] == "ok"
    assert out["kpis"]["peak_attention"]["wiki"]["value"] == 9000
    assert out["kpis"]["peak_attention"]["trends"]["value"] == 95
    assert out["kpis"]["edit_bursts"]["total_edits"] == 18
    assert out["kpis"]["discourse_sample"] == 12
    assert out["kpis"]["dominant_hissiyat"]["id"] == "positive_support"
    assert out["peak_lag"] is not None
    assert out["peak_lag"]["abs_lag_days"] == 1
    assert len(out["anomalies"]) >= 1


def test_unified_360_gracefully_degrades_when_trends_unconfigured_or_discourse_fails():
    days = _sample_days(20)
    scope = Unified360Scope(topic="İstanbul", language="tr", geo="TR", window="30d")

    def broken_discourse(_s):
        raise RuntimeError("upstream_timeout")

    out = run_unified_360(
        scope,
        trends_key=None,  # No Google Trends key configured
        wiki_runner=lambda _s: {"status": "ok", "data": _fake_wiki_data(days, "İstanbul"), "error": None, "auto_resolved": True},
        discourse_runner=broken_discourse,
    )
    assert out["sub_status"]["wiki"]["status"] == "ok"
    assert out["sub_status"]["trends"]["status"] == "not_configured"
    assert out["sub_status"]["discourse"]["status"] == "unavailable"
    assert out["wiki"] is not None and out["trends"] is None and out["discourse"] is None
    assert out["kpis"]["peak_attention"]["wiki"]["title"] == "İstanbul"
    assert out["kpis"]["discourse_sample"] == 0
    assert len(out["anomalies"]) >= 1


def test_unified_360_auto_wiki_resolution_picks_best_candidate(monkeypatch):
    days = _sample_days(20)
    scope = Unified360Scope(topic="Antonelli", language="en", geo="worldwide", window="custom", start=days[0], end=days[-1])

    monkeypatch.setattr(
        "app.core.unified_study.resolve_wiki_choices",
        lambda _ws: {
            "slots": [{
                "field": "title",
                "requested_title": "Antonelli",
                "status": "choice_required",
                "reason": "wiki_disambiguation",
                "candidates": [
                    {"title": "Andrea Kimi Antonelli", "requested_title": "Antonelli", "page_id": 777,
                     "article_url": "https://en.wikipedia.org/wiki/Andrea_Kimi_Antonelli"},
                    {"title": "Antonelli (surname)", "requested_title": "Antonelli", "page_id": 888,
                     "article_url": "https://en.wikipedia.org/wiki/Antonelli_(surname)"},
                ],
            }],
            "articles": [],
            "resolved_at": "2026-11-26T12:00:00+00:00",
        },
    )
    monkeypatch.setattr(
        "app.core.unified_study.run_wiki_pageviews",
        lambda _ws, confirmed, include_edits=False: {
            **_fake_wiki_data(days, confirmed["articles"][0]["title"]),
            "edition": "en",
            "page_id": confirmed["articles"][0]["page_id"],
        },
    )

    outcome = _default_wiki_runner(scope)
    assert outcome["status"] == "ok"
    assert outcome["auto_resolved"] is True
    assert outcome["data"]["title"] == "Andrea Kimi Antonelli"
    assert outcome["data"]["page_id"] == 777


def test_unified_360_api_endpoint_and_ai_routes(monkeypatch):
    days = _sample_days(20)
    wiki_data = _fake_wiki_data(days)
    trends_data = _fake_trends_data(days)
    discourse_data = _fake_discourse_data()

    monkeypatch.setattr(
        "app.api.v1.research_workspace.run_unified_360",
        lambda scope, trends_key=None, fixture_transport=None, **_kw: run_unified_360(
            scope,
            wiki_runner=lambda _s: {"status": "ok", "data": wiki_data, "error": None, "auto_resolved": True},
            trends_runner=lambda _s: {"status": "ok", "data": trends_data, "error": None},
            discourse_runner=lambda _s: {"status": "ok", "data": discourse_data, "error": None},
        ),
    )

    class FakeProvider:
        name = "gemini"
        model = "gemini-2.5-flash"

        def analyze(self, system_prompt: str, user_payload: dict) -> dict:
            if "representative_posts" in user_payload:
                return {
                    "headline": "Kimi Antonelli etrafında şampiyonluk heyecanı öne çıkıyor.",
                    "summary": "Paylaşımlar genç pilotun hafta sonu performansına ve podyum beklentisine odaklanıyor.",
                    "dominant_themes": ["Hafta sonu performansı", "Podyum beklentisi"],
                    "caveat": "N=12 paylaşım genel kamuoyunu temsil etmez.",
                }
            return {
                "headline": "Yarış hafta sonu ilgide belirgin zirve yarattı.",
                "summary": "Google Trends zirvesi Wikipedia okumasından 1 gün önce gerçekleşti.",
                "hypotheses": [
                    {"claim": "Resmi yarış haberi ilgiyi tetikledi.", "evidence_ids": ["E1"], "relationship": "possible_catalyst"},
                ],
                "divergence_or_lag_insight": "Arama ilgisi Wikipedia'yı 1 gün önceden takip etti.",
                "uncertainty_note": "Zaman örtüşmesi nedensellik kanıtlamaz.",
                "follow_up_questions": [],
                "abstained": False,
            }

    monkeypatch.setattr(
        "app.core.event_analyst.collect_dated_evidence",
        lambda run, target_date, language="en", **kw: {
            "target_date": target_date,
            "window_start": target_date,
            "window_end": target_date,
            "sources_attempted": ["google_news:Kimi Antonelli"],
            "source_warnings": [],
            "evidence": [{
                "id": "E1",
                "source_type": "google_news",
                "title": "Kimi Antonelli yarışta parladı",
                "publisher": "Motorsport",
                "published_date": target_date,
                "url": "https://example.com/antonelli-race",
                "snippet": "Kimi Antonelli hafta sonu yarışında dikkat çekti.",
                "relevance_note": "Spike window",
            }],
        },
    )

    app = create_app(Settings(local_research="1", environment="development", gemini_api_key=SecretStr("fake-key-for-unit-test")))
    app.state.event_analyst_provider = FakeProvider()
    headers = {"X-Hissiyat-Local-Research": "1"}

    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        res = client.post(
            "/api/v1/local/workspace/runs/unified-360",
            headers=headers,
            json={"topic": "Kimi Antonelli", "language": "tr", "geo": "TR", "window": "30d"},
        )
        assert res.status_code == 201
        token = res.headers["X-Hissiyat-Workspace-Session"]
        run = res.json()
        assert run["source"] == "unified_360"
        assert run["status"] == "completed"
        run_id = run["id"]

        auth_headers = {**headers, "X-Hissiyat-Workspace-Session": token}
        # explain-date works on unified_360
        exp = client.post(
            f"/api/v1/local/workspace/runs/{run_id}/explain-date",
            headers=auth_headers,
            json={"date": days[-4], "language": "tr"},
        )
        assert exp.status_code == 200
        assert exp.json()["ai_status"] == "verified"

        # ai-brief works on unified_360
        brief = client.post(
            f"/api/v1/local/workspace/runs/{run_id}/ai-brief",
            headers=auth_headers,
            json={"language": "tr"},
        )
        assert brief.status_code == 200
        assert brief.json()["ai_status"] == "verified"

        # discourse-brief works on unified_360
        dbrief = client.post(
            f"/api/v1/local/workspace/runs/{run_id}/discourse-brief",
            headers=auth_headers,
            json={"language": "tr"},
        )
        assert dbrief.status_code == 200
        assert dbrief.json()["ai_status"] == "verified"
        assert "şampiyonluk" in dbrief.json()["brief"]["headline"].lower()

        # Verify privacy stripping in snapshot()
        snap = snapshot(run)
        snap_str = json.dumps(snap)
        assert "PRIVATE_RAW_POST_MUST_BE_STRIPPED_ON_SAVE" not in snap_str
        assert "PRIVATE_TALK_POST_MUST_BE_STRIPPED_ON_SAVE" not in snap_str
        assert snap["run"]["result"]["data"]["discourse"]["excerpts"] == []
        assert snap["run"]["result"]["data"]["discourse"]["editorial_excerpts"] == []
        assert snap["run"]["result"]["data"]["discourse"]["excerpts_stripped_on_save"] is True


def test_history_filtering_sorting_and_compare_summary():
    days = _sample_days(20)
    run_a = {
        "id": "a" * 32,
        "source": "unified_360",
        "status": "completed",
        "scope": {"source": "unified_360", "topic": "İstanbul", "language": "tr", "geo": "TR", "start": days[0], "end": days[-1]},
        "result": {"kind": "unified_360", "data": {
            "topic": "İstanbul", "language": "tr", "geo": "TR", "start": days[0], "end": days[-1],
            "wiki": _fake_wiki_data(days, "İstanbul"), "trends": None, "discourse": _fake_discourse_data("İstanbul"),
            "anomalies": [{"date": days[-4], "kind": "peak"}], "peak_lag": None,
        }},
        "created_at": "2026-11-20T10:00:00+00:00",
        "saved_at": "2026-11-20T10:05:00+00:00",
        "meta": {"custom_title": "İstanbul Deprem Gündemi", "note": "Tez bölümü 4", "tags": ["sehir", "gundem"], "pinned": True},
    }
    run_b = {
        "id": "b" * 32,
        "source": "discourse",
        "status": "completed",
        "scope": {"source": "discourse", "query": "Formula 1", "language": "en", "sources": ["bluesky"]},
        "result": {"kind": "discourse", "data": _fake_discourse_data("Formula 1")},
        "created_at": "2026-11-25T10:00:00+00:00",
        "saved_at": "2026-11-25T10:05:00+00:00",
        "meta": {"custom_title": None, "note": None, "tags": ["motorsport"], "pinned": False},
    }

    # Pinned runs sort first even when older
    ordered = filter_and_sort_history([run_b, run_a])
    assert [r["id"] for r in ordered] == [run_a["id"], run_b["id"]]

    # Filter by q matches note/tags/title
    assert [r["id"] for r in filter_and_sort_history([run_a, run_b], q="tez")] == [run_a["id"]]
    assert [r["id"] for r in filter_and_sort_history([run_a, run_b], q="motorsport")] == [run_b["id"]]

    # Filter by kind, language, pinned_only
    assert [r["id"] for r in filter_and_sort_history([run_a, run_b], kind="unified_360")] == [run_a["id"]]
    assert [r["id"] for r in filter_and_sort_history([run_a, run_b], language="en")] == [run_b["id"]]
    assert [r["id"] for r in filter_and_sort_history([run_a, run_b], pinned_only=True)] == [run_a["id"]]

    # Compare summary extracts KPIs without any excerpts
    summary = summarize_run_for_compare(run_a)
    assert summary["primary_peak"]["value"] == 9000
    assert summary["edit_activity"]["total_edits"] == 18
    assert summary["discourse_sample"] == 12
    assert summary["hissiyat_profile"]["total_analyzed"] == 12
    assert "PRIVATE_RAW_POST" not in json.dumps(summary)
