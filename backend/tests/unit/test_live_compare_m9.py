"""Milestone 9 unit tests: Live Multi-Topic Comparison (2–4 Topics), Fresh-Session E2E & Stopwords."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import Settings
import app.core.live_compare as lc_mod
from app.core.live_compare import (
    COMPARE_TOTAL_GPU_CAP,
    LiveCompareScope,
    generate_compare_brief,
    per_side_neural_cap,
    run_live_compare_study,
)
from app.core.topic_model import combined_stop_words
from app.core.workspace_history import snapshot
from app.main import create_app


def _make_fake_side(
    topic: str,
    *,
    wiki_base: int,
    trends_base: int,
    pos_pct: float,
    con_pct: float,
    keywords: list[tuple[str, int]],
    secret_excerpt: str,
) -> dict:
    return {
        "topic": topic,
        "language": "en",
        "geo": "worldwide",
        "window": "30d",
        "start": "2026-11-01",
        "end": "2026-11-04",
        "wiki_auto_resolved": False,
        "sub_status": {
            "wiki": {"status": "ok", "error": None},
            "trends": {"status": "ok", "error": None},
            "discourse": {"status": "ok", "error": None},
        },
        "wiki": {
            "title": topic,
            "edition": "en",
            "start": "2026-11-01",
            "end": "2026-11-04",
            "points": [
                {"date": "2026-11-01", "value": wiki_base, "status": "observed"},
                {"date": "2026-11-02", "value": wiki_base * 2, "status": "observed"},
                {"date": "2026-11-03", "value": wiki_base + 500, "status": "observed"},
            ],
            "summary": {
                "total": wiki_base * 4 + 500,
                "observed_days": 3,
                "missing_days": 0,
                "peak_views": wiki_base * 2,
                "peak_day": "2026-11-02",
                "peak_ties": 1,
            },
            "edit_activity": {
                "total_edits": 18,
                "active_days": 3,
                "peak_day": "2026-11-02",
                "peak_edits": 9,
                "mean_daily_edits": 6.0,
                "peak_ratio": 1.5,
                "truncated": False,
                "daily": [],
            },
        },
        "trends": {
            "source": "google_trends_research",
            "term": topic,
            "cadence": "daily",
            "points": [
                {"date": "2026-11-01", "value": trends_base, "status": "observed"},
                {"date": "2026-11-02", "value": trends_base + 25, "status": "observed"},
                {"date": "2026-11-03", "value": trends_base + 10, "status": "observed"},
            ],
        },
        "paired_days": 3,
        "direction": "same",
        "directions": ["rising", "rising"],
        "summaries": [],
        "trends_ambiguous_zero": 0,
        "anomalies": [
            {"date": "2026-11-02", "value": wiki_base * 2, "baseline": wiki_base, "ratio": 2.0, "z_score": 4.2, "kind": "peak", "series_label": "Wikipedia"},
            {"date": "2026-11-02", "value": trends_base + 25, "baseline": trends_base, "ratio": 1.5, "z_score": 3.5, "kind": "peak", "series_label": "Google Trends"},
        ],
        "divergences": [],
        "peak_lag": None,
        "discourse": {
            "query": topic,
            "language": "en",
            "sample_size": 20,
            "sources_requested": ["bluesky", "hackernews"],
            "sources_active": ["bluesky", "hackernews"],
            "filtering_funnel": {
                "raw_fetched": 45,
                "excluded_irrelevant": 15,
                "excluded_news_bots": 6,
                "excluded_neural_news": 4,
                "human_sample_n": 20,
            },
            "hissiyat_profile": {
                "total_analyzed": 20,
                "multi_label": True,
                "unclassified_count": 4,
                "neutral_informational_count": 4,
                "neutral_informational_percent": 20.0,
                "dimensions": [
                    {"id": "experience", "count": 4, "share_percent": 20.0},
                    {"id": "need_question", "count": 3, "share_percent": 15.0},
                    {"id": "concern_critique", "count": int(con_pct / 5), "share_percent": con_pct},
                    {"id": "positive_support", "count": int(pos_pct / 5), "share_percent": pos_pct},
                ],
            },
            "nlp_engine": "hybrid_gpu_v2",
            "gpu_accelerated": True,
            "model_label_tr": "Hibrit GPU · Qwen2.5-3B",
            "model_label_en": "Hybrid GPU · Qwen2.5-3B",
            "nlp_telemetry": {
                "engine": "hybrid_gpu_v2",
                "model_id": "Qwen/Qwen2.5-3B-Instruct",
                "device": "cuda:0 (RTX 3060)",
                "gpu_accelerated": True,
                "inference_ms": 2100,
                "lexical_labeled_count": 8,
                "neural_promoted_count": 6,
                "lexical_vetoed_count": 2,
                "excluded_neural_news": 4,
                "fallback_reason": None,
            },
            "themes": [{"id": "theme-1", "label": " · ".join(k for k, _ in keywords[:3]), "size": 12, "share_percent": 60.0, "keywords": [k for k, _ in keywords]}],
            "top_keywords": [{"term": k, "doc_count": c} for k, c in keywords],
            "excerpts": [
                {"id": "P1", "source": "bluesky", "published_at": "2026-11-02T10:00:00+00:00", "dimensions": ["positive_support"], "provenance": "hybrid", "excerpt": secret_excerpt}
            ],
            "editorial_excerpts": [],
            "excerpts_stripped_on_save": False,
        },
        "kpis": {
            "peak_attention": {
                "wiki": {"value": wiki_base * 2, "date": "2026-11-02", "title": topic, "total": wiki_base * 4 + 500},
                "trends": {"value": trends_base + 25, "date": "2026-11-02", "term": topic, "cadence": "daily"},
            },
            "edit_bursts": {"total_edits": 18, "active_days": 3, "peak_day": "2026-11-02", "peak_edits": 9, "peak_ratio": 1.5},
            "peak_lag": None,
            "anomaly_count": 2,
            "discourse_sample": 20,
            "dominant_hissiyat": {"id": "positive_support", "count": int(pos_pct / 5), "share_percent": pos_pct},
        },
        "resolved_at": "2026-11-04T00:00:00+00:00",
        "collected_at": "2026-11-04T00:00:00+00:00",
    }


def test_expanded_english_filler_stopwords_in_topic_model():
    stops = set(combined_stop_words())
    for filler in (
        "people", "not", "said", "just", "like", "think", "know", "would", "could", "should",
        "really", "actually", "thing", "things", "going", "also", "even", "still", "much",
        "well", "good", "make", "want", "back", "look", "right", "time", "says", "told",
        "one", "get", "got", "see", "way", "been", "more", "most", "some", "very",
        "use", "using", "used", "ask", "asked", "new", "don", "don't", "better", "need", "needed", "work", "lol",
    ):
        assert filler in stops, f"Expected English filler stopword missing: {filler}"


def test_wiki_no_article_disambiguation_and_parallel_concurrency(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    import time as _time

    import app.core.unified_study as u360_mod
    import app.core.wiki_pageviews as wp_mod

    # 1. _pick_best_candidate skips disambiguation descriptions and unrelated stubs
    candidates = [
        {"title": "Antigravity (disambiguation)", "page_id": 1, "description": "Wikimedia disambiguation page"},
        {"title": "Completely Unrelated Topic", "page_id": 2, "description": "1984 novel"},
    ]
    assert u360_mod._pick_best_candidate(candidates, "Antigravity") is None

    candidates_with_match = [
        {"title": "Cursor (disambiguation)", "page_id": 1, "description": "Wikimedia disambiguation page"},
        {"title": "Cursor (company)", "page_id": 2, "description": "AI-native code editor Cursor"},
    ]
    best = u360_mod._pick_best_candidate(candidates_with_match, "Cursor")
    assert best is not None and best["title"] == "Cursor (company)"

    # 2. Missing Wikipedia page yields calm status="no_article" (NOT "unavailable")
    scope_missing = u360_mod.Unified360Scope(topic="BrandNewUnlistedTool", language="en", geo="worldwide", window="30d")
    monkeypatch.setattr(
        u360_mod,
        "resolve_wiki_choices",
        lambda _s, **_kw: {"slots": [{"field": "title", "status": "not_found", "candidates": [], "reason": "wiki_article_missing"}], "articles": [], "resolved_at": "2026-11-04T00:00:00+00:00"},
    )
    missing_res = u360_mod._default_wiki_runner(scope_missing)
    assert missing_res["status"] == "no_article"

    # 3. Parallel calls with allow_concurrent=True never fail with busy (429)
    def _fake_read_json(url: str):
        _time.sleep(0.03)
        return {"query": {"pages": [{"title": "ChatGPT", "pageid": 123, "ns": 0, "contentmodel": "wikitext", "pageprops": {}}]}}

    monkeypatch.setattr(wp_mod, "read_json", _fake_read_json)
    wscope = wp_mod.WikiPageviewScope(source="wiki_pageviews", edition="en", title="ChatGPT", start="2026-11-01", end="2026-11-04")
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: wp_mod.resolve_wiki_choices(wscope, allow_concurrent=True), range(4)))
    assert all(len(r["articles"]) == 1 and r["articles"][0]["title"] == "ChatGPT" for r in results)


def test_dynamic_gpu_cap_respects_42_post_ceiling_and_releases_cuda_cache(monkeypatch):
    assert COMPARE_TOTAL_GPU_CAP == 42
    assert per_side_neural_cap(2) == 20 and 2 * per_side_neural_cap(2) <= 42
    assert per_side_neural_cap(3) == 14 and 3 * per_side_neural_cap(3) <= 42
    assert per_side_neural_cap(4) == 10 and 4 * per_side_neural_cap(4) <= 42

    cache_calls: list[bool] = []
    monkeypatch.setattr(lc_mod, "release_cuda_cache", lambda: cache_calls.append(True) or True)

    scope = LiveCompareScope(topics=["ChatGPT", "Gemini", "Claude"], language="en", geo="worldwide", window="30d")
    res = run_live_compare_study(
        scope,
        side_runner=lambda c: _make_fake_side(c.topic, wiki_base=10000, trends_base=50, pos_pct=40.0, con_pct=15.0, keywords=[("coding", 6)], secret_excerpt="RAW"),
        without_model_mode=True,
    )
    assert res["gpu_cap_per_side"] == 14
    assert len(cache_calls) == 1


def test_live_compare_2way_backward_compat_and_structured_diffs():
    scope = LiveCompareScope(topic_a="ChatGPT", topic_b="Claude", language="en", geo="", window="30d")
    assert scope.geo == "worldwide"
    assert scope.topics == ["ChatGPT", "Claude"]

    side_a = _make_fake_side(
        "ChatGPT",
        wiki_base=50000,
        trends_base=65,
        pos_pct=45.0,
        con_pct=20.0,
        keywords=[("coding", 10), ("pricing", 8), ("openai", 9), ("voice", 6), ("people", 12)],
        secret_excerpt="RAW_CHATGPT_EXCERPT_DO_NOT_SAVE",
    )
    side_b = _make_fake_side(
        "Claude",
        wiki_base=22000,
        trends_base=40,
        pos_pct=60.0,
        con_pct=15.0,
        keywords=[("coding", 11), ("pricing", 6), ("anthropic", 9), ("artifacts", 7), ("said", 14)],
        secret_excerpt="RAW_CLAUDE_EXCERPT_DO_NOT_SAVE",
    )

    res = run_live_compare_study(
        scope,
        side_runner=lambda child: side_a if child.topic == "ChatGPT" else side_b,
        without_model_mode=True,
    )

    # 1. Aligned timelines carry both values map and legacy a/b keys
    aligned = res["aligned_series"]
    assert aligned["slots"] == ["A", "B"]
    assert aligned["trends_days"] == 3
    assert aligned["wiki_days"] == 3
    assert aligned["trends"][1]["a"] == 90.0
    assert aligned["trends"][1]["b"] == 65.0
    assert aligned["trends"][1]["values"] == {"A": 90.0, "B": 65.0}
    assert aligned["wiki"][1]["values"] == {"A": 100000.0, "B": 44000.0}

    # 2. 4-Dimension Hissiyat Face-Off deltas & leaders
    by_dim = {row["id"]: row for row in res["hissiyat_diff"]}
    assert by_dim["positive_support"]["delta_pct"] == -15.0
    assert by_dim["positive_support"]["leader"] == "b"
    assert by_dim["positive_support"]["leader_slot"] == "B"
    assert by_dim["positive_support"]["spread"] == 15.0
    assert by_dim["concern_critique"]["delta_pct"] == 5.0
    assert by_dim["concern_critique"]["leader_slot"] == "A"
    assert by_dim["experience"]["leader_slot"] == "tie"

    # 3. Ingredient-diff style shared vs unique themes (with filler words stripped!)
    td = res["theme_diff"]
    shared_terms = {item["term"] for item in td["shared_themes"]}
    unique_a_terms = {item["term"] for item in td["unique_a_themes"]}
    unique_b_terms = {item["term"] for item in td["unique_b_themes"]}
    assert shared_terms == {"coding", "pricing"}
    assert unique_a_terms == {"openai", "voice"}
    assert unique_b_terms == {"anthropic", "artifacts"}
    assert "people" not in shared_terms | unique_a_terms | unique_b_terms
    assert "said" not in shared_terms | unique_a_terms | unique_b_terms

    # 4. KPI matrix merged distinct anomaly dates
    assert res["kpi_matrix"]["a"]["merged_anomaly_dates"] == 1
    assert res["kpi_matrix"]["b"]["merged_anomaly_dates"] == 1
    assert res["kpi_matrix"]["leaders"]["wiki_total_slot"] == "A"
    assert res["kpi_matrix"]["leaders"]["trends_peak_slot"] == "A"


def test_live_compare_4way_multi_topic_diffs_and_all_sides_privacy_strip():
    scope = LiveCompareScope(
        topics=["Cursor", "Antigravity", "Codex", "Claude Code"],
        language="en",
        geo="worldwide",
        window="30d",
    )
    assert len(scope.child_scopes()) == 4

    sides_by_topic = {
        "Cursor": _make_fake_side(
            "Cursor", wiki_base=30000, trends_base=60, pos_pct=40.0, con_pct=25.0,
            keywords=[("agents", 10), ("pricing", 8), ("composer", 7)], secret_excerpt="SECRET_SLOT_A_CURSOR",
        ),
        "Antigravity": _make_fake_side(
            "Antigravity", wiki_base=25000, trends_base=55, pos_pct=55.0, con_pct=10.0,
            keywords=[("agents", 9), ("deepmind", 8), ("artifacts", 6)], secret_excerpt="SECRET_SLOT_B_AGY",
        ),
        "Codex": _make_fake_side(
            "Codex", wiki_base=40000, trends_base=70, pos_pct=35.0, con_pct=20.0,
            keywords=[("agents", 11), ("pricing", 5), ("sandbox", 7)], secret_excerpt="SECRET_SLOT_C_CODEX",
        ),
        "Claude Code": _make_fake_side(
            "Claude Code", wiki_base=20000, trends_base=50, pos_pct=65.0, con_pct=15.0,
            keywords=[("agents", 12), ("terminal", 9)], secret_excerpt="SECRET_SLOT_D_CLAUDE_CODE",
        ),
    }

    res = run_live_compare_study(
        scope,
        side_runner=lambda c: sides_by_topic[c.topic],
        without_model_mode=True,
    )

    assert res["topics"] == ["Cursor", "Antigravity", "Codex", "Claude Code"]
    assert [s["slot"] for s in res["sides"]] == ["A", "B", "C", "D"]
    assert res["gpu_cap_per_side"] == 10

    # Multi-series aligned_series covers A, B, C, D
    assert res["aligned_series"]["slots"] == ["A", "B", "C", "D"]
    pt = res["aligned_series"]["trends"][1]
    assert pt["values"] == {"A": 85.0, "B": 80.0, "C": 95.0, "D": 75.0}

    # Hissiyat face-off detects slot D as positive_support leader (65% vs min 35% -> spread 30.0)
    by_dim = {r["id"]: r for r in res["hissiyat_diff"]}
    assert by_dim["positive_support"]["leader_slot"] == "D"
    assert by_dim["positive_support"]["spread"] == 30.0
    assert by_dim["concern_critique"]["leader_slot"] == "A"
    assert set(by_dim["positive_support"]["by_slot"].keys()) == {"A", "B", "C", "D"}

    # Shared vs unique across 4 slots
    shared_map = {item["term"]: item["slots"] for item in res["theme_diff"]["shared_themes"]}
    assert shared_map["agents"] == ["A", "B", "C", "D"]
    assert shared_map["pricing"] == ["A", "C"]
    ubs = res["theme_diff"]["unique_by_slot"]
    assert {t["term"] for t in ubs["A"]} == {"composer"}
    assert {t["term"] for t in ubs["B"]} == {"deepmind", "artifacts"}
    assert {t["term"] for t in ubs["C"]} == {"sandbox"}
    assert {t["term"] for t in ubs["D"]} == {"terminal"}

    # KPI leader across 4 sides is C (Codex)
    assert res["kpi_matrix"]["leaders"]["wiki_total_slot"] == "C"
    assert res["kpi_matrix"]["leaders"]["trends_peak_slot"] == "C"

    # Privacy boundary: snapshot strips raw excerpts across ALL 4 sides + legacy side_a/side_b
    snap = snapshot({
        "id": "a" * 32,
        "draft_id": "b" * 32,
        "version": 1,
        "source": "compare_live",
        "scope": scope.model_dump(),
        "status": "completed",
        "created_at": "2026-11-04T00:00:00+00:00",
        "result": {"kind": "compare_live", "data": res},
        "evidence": [],
    })
    dumped = str(snap)
    for secret in ("SECRET_SLOT_A_CURSOR", "SECRET_SLOT_B_AGY", "SECRET_SLOT_C_CODEX", "SECRET_SLOT_D_CLAUDE_CODE"):
        assert secret not in dumped
    stored = snap["run"]["result"]["data"]
    assert stored["excerpts_stripped_on_save"] is True
    assert "_child_studies" not in stored
    assert all(side["excerpts"] == [] and side["excerpts_stripped_on_save"] is True for side in stored["sides"])


def test_compare_live_fresh_session_e2e_and_child_runs_and_brief(monkeypatch):
    """Regression test for 'Bu çalışma bulunamadı': fresh client with NO prior session cookie
    calls POST /runs/compare-live, uses returned session token to immediately GET /runs/{run.id}
    AND every child 360° run, and verifies HTTP 200 across the board."""
    sides_by_topic = {
        "ChatGPT": _make_fake_side(
            "ChatGPT", wiki_base=80000, trends_base=75, pos_pct=40.0, con_pct=25.0,
            keywords=[("coding", 10), ("openai", 8)], secret_excerpt="GPT_SECRET_RAW",
        ),
        "Gemini": _make_fake_side(
            "Gemini", wiki_base=65000, trends_base=70, pos_pct=50.0, con_pct=15.0,
            keywords=[("coding", 9), ("google", 8)], secret_excerpt="GEMINI_SECRET_RAW",
        ),
        "Claude": _make_fake_side(
            "Claude", wiki_base=45000, trends_base=55, pos_pct=60.0, con_pct=10.0,
            keywords=[("coding", 11), ("anthropic", 9)], secret_excerpt="CLAUDE_SECRET_RAW",
        ),
    }

    import app.api.v1.research_workspace as rw_mod

    monkeypatch.setattr(
        rw_mod,
        "run_live_compare_study",
        lambda scope, **_kw: run_live_compare_study(
            scope,
            side_runner=lambda c: sides_by_topic[c.topic],
            without_model_mode=True,
        ),
    )

    class _MockProvider:
        model = "gemini-2.5-flash"

        def analyze(self, _prompt, _payload):
            return {
                "headline": "ChatGPT leads attention volume while Claude leads supporter praise across the 3-way matchup",
                "summary": "ChatGPT generated the largest search and encyclopedia peaks, Gemini maintained balanced mid-pack engagement, and Claude led positive user praise. All three converged on coding workflows.",
                "contrast_bullets": [
                    "ChatGPT led raw Wikipedia readership and Google Trends peaks.",
                    "Claude recorded the strongest supporter share with lower critique.",
                    "Coding served as the primary shared discourse theme across all three assistants.",
                ],
                "caveat": "Public platform samples are not population-representative and do not prove causation.",
            }

    monkeypatch.setattr(rw_mod, "event_analyst_provider", lambda _req: (_MockProvider(), None))

    app = create_app(Settings(_env_file=None, environment="development", local_research="1", gemini_api_key=None, nlp_engine="lexical"))
    client = TestClient(app, base_url="http://127.0.0.1:8066", client=("127.0.0.1", 50000))
    # Fresh client: NO X-Hissiyat-Workspace-Session header beforehand!
    headers = {"X-Hissiyat-Local-Research": "1"}

    caps = client.get("/api/v1/local/workspace/capabilities", headers=headers)
    assert caps.status_code == 200
    assert caps.json()["workspace_protocol"] == "research-workspace-v17"

    res = client.post(
        "/api/v1/local/workspace/runs/compare-live",
        headers=headers,
        json={"topics": ["ChatGPT", "Gemini", "Claude"], "language": "en", "geo": "worldwide", "window": "30d"},
    )
    assert res.status_code == 201
    token = res.headers["X-Hissiyat-Workspace-Session"]
    assert len(token) == 32
    body = res.json()
    run_id = body["id"]
    data = body["result"]["data"]
    assert "_child_studies" not in data
    assert data["topics"] == ["ChatGPT", "Gemini", "Claude"]
    assert len(data["sides"]) == 3

    # Immediately GET /runs/{run_id} using the newly minted session token -> MUST return HTTP 200!
    fetched = client.get(
        f"/api/v1/local/workspace/runs/{run_id}",
        headers={**headers, "X-Hissiyat-Workspace-Session": token},
    )
    assert fetched.status_code == 200
    assert fetched.json()["result"]["kind"] == "compare_live"
    assert fetched.json()["result"]["data"]["topics"] == ["ChatGPT", "Gemini", "Claude"]

    # Every one of the 3 child 360° runs must be immediately readable with HTTP 200!
    for side in data["sides"]:
        cid = side["child_run_id"]
        assert cid and len(cid) == 32
        child_res = client.get(
            f"/api/v1/local/workspace/runs/{cid}",
            headers={**headers, "X-Hissiyat-Workspace-Session": token},
        )
        assert child_res.status_code == 200
        assert child_res.json()["result"]["data"]["topic"] == side["topic"]

    # Multi-topic AI comparative brief works cleanly
    brief = client.post(
        f"/api/v1/local/workspace/runs/{run_id}/compare-brief",
        headers={**headers, "X-Hissiyat-Workspace-Session": token},
        json={"language": "en"},
    )
    assert brief.status_code == 200
    bdata = brief.json()
    assert bdata["ai_status"] == "verified"
    assert bdata["topics"] == ["ChatGPT", "Gemini", "Claude"]
    assert len(bdata["brief"]["contrast_bullets"]) == 3

    # Missing Gemini key degrades cleanly
    no_key = generate_compare_brief(body, "tr", provider=None)
    assert no_key["ai_status"] == "key_missing"
