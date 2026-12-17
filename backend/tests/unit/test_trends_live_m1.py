"""Comprehensive M1 tests for unlocked Google Trends Research API v1beta & Wiki+Trends cross-source."""

from datetime import date, timedelta
import json
from time import monotonic, sleep
from unittest.mock import Mock

from fastapi.testclient import TestClient
from pydantic import SecretStr
import pytest

from app import local_workspace
from app.core.config import Settings
from app.core.trends_research import GraphError, parse_v1beta_graph
from app.main import create_app
from app.trends_preview import clear_trends_cache, run_live_trends_graph

ROOT = "/api/v1/local/workspace"
HEADER = "X-Hissiyat-Workspace-Session"
LOCAL = {"X-Hissiyat-Local-Research": "1"}


@pytest.fixture(autouse=True)
def _reset_cache():
    clear_trends_cache()
    yield
    clear_trends_cache()


def make_daily_points(start: date, values: list[int]) -> list[dict]:
    return [{"date": (start + timedelta(days=i)).isoformat(), "value": val} for i, val in enumerate(values)]


def workspace_client(*, api_key: str | None = "test-live-key-not-real", persistence: bool = False):
    settings = Settings(
        _env_file=None,
        environment="development",
        local_research="1",
        local_interpretation="1",
        workspace_persistence=persistence,
        google_trends_api_key=api_key,
    )
    return TestClient(create_app(settings), base_url="http://127.0.0.1:8066", client=("127.0.0.1", 50000))


def create_draft(client: TestClient, scope: dict, headers=LOCAL):
    created = client.post(ROOT + "/drafts", json={"source": scope["source"]}, headers=headers)
    assert created.status_code == 201
    token = created.headers[HEADER]
    owner = {**LOCAL, HEADER: token}
    draft_body = created.json()
    updated = client.patch(
        f"{ROOT}/drafts/{draft_body['id']}",
        json={"version": draft_body["version"], "scope": scope},
        headers=owner,
    )
    assert updated.status_code == 200
    return updated.json(), owner


def wait_run(client: TestClient, run: dict, headers: dict):
    deadline = monotonic() + 5
    while monotonic() < deadline:
        current = client.get(f"{ROOT}/runs/{run['id']}", headers=headers).json()
        if current["status"] != "running":
            return current
        sleep(0.01)
    pytest.fail("Workspace run did not finish in time")


def test_parse_v1beta_graph_single_term_daily_with_gaps_and_ambiguous_zero():
    payload = {
        "lines": [{
            "term": "yapay zeka",
            "points": [
                {"date": "2026-09-01", "value": 42},
                {"date": "2026-09-02", "value": 0},
                # 2026-09-03 intentionally missing to verify calendar gap fill
                {"date": "2026-09-04", "value": 85},
                {"date": "2026-09-05", "value": 60},
            ],
        }],
    }
    parsed = parse_v1beta_graph(payload, terms=["yapay zeka"], geography="TR", start_month="2026-09", end_month="2026-10")
    assert parsed["source"] == "google_trends_research"
    assert parsed["cadence"] == "daily"
    assert parsed["requested_geography"] == "TR"
    assert parsed["geography_label_basis"] == "requested_parameter"
    points = parsed["series"][0]["points"]
    assert [(p["date"], p["status"], p["value"]) for p in points] == [
        ("2026-09-01", "observed", 42),
        ("2026-09-02", "observed", 0),
        ("2026-09-03", "missing", None),
        ("2026-09-04", "observed", 85),
        ("2026-09-05", "observed", 60),
    ]
    summary = parsed["summary"]
    assert summary["nonzero"] == 3
    assert summary["ambiguous_zero"] == 1
    assert summary["missing"] == 1
    assert summary["peak_period"] == "2026-09-04"
    assert summary["peak_value"] == 85
    assert summary["direction"] == "increased"


@pytest.mark.parametrize(("dates", "expected_cadence"), [
    (["2026-01-04", "2026-01-11", "2026-01-18", "2026-01-25"], "weekly"),
    (["2025-01-01", "2025-02-01", "2025-03-01", "2025-04-01"], "monthly"),
    (["2022-01-01", "2023-01-01", "2024-01-01"], "yearly"),
])
def test_parse_v1beta_graph_infers_weekly_monthly_and_yearly_cadences(dates, expected_cadence):
    payload = {"lines": [{"term": "solar", "points": [{"date": d, "value": 10 + i * 5} for i, d in enumerate(dates)]}]}
    parsed = parse_v1beta_graph(payload, terms=["solar"], geography="worldwide", start_month="2022-01", end_month="2026-02")
    assert parsed["cadence"] == expected_cadence
    assert parsed["requested_geography"] == "worldwide"


def test_parse_v1beta_graph_multi_term_aligns_series_and_rejects_bad_data():
    payload = {
        "lines": [
            {"term": "wind energy", "points": [{"date": "2026-09-01", "value": 15}, {"date": "2026-09-02", "value": 25}]},
            {"term": "solar energy", "points": [{"date": "2026-09-01", "value": 40}, {"date": "2026-09-03", "value": 55}]},
        ],
    }
    parsed = parse_v1beta_graph(payload, terms=["solar energy", "wind energy"], geography="DE", start_month="2026-09", end_month="2026-10")
    assert parsed["terms"] == ["solar energy", "wind energy"]
    assert [p["date"] for p in parsed["series"][0]["points"]] == ["2026-09-01", "2026-09-02", "2026-09-03"]
    assert [p["date"] for p in parsed["series"][1]["points"]] == ["2026-09-01", "2026-09-02", "2026-09-03"]
    assert parsed["series"][1]["points"][2]["status"] == "missing"

    with pytest.raises(GraphError, match="invalid_observed_value"):
        parse_v1beta_graph(
            {"lines": [{"term": "solar", "points": [{"date": "2026-09-01", "value": -1}]}]},
            terms=["solar"], geography="US", start_month="2026-09", end_month="2026-10",
        )


def test_live_trends_ttl_cache_protects_quota_and_never_stores_key():
    wire = {"lines": [{"term": "career", "points": make_daily_points(date(2026, 9, 1), [20, 30, 40])}]}
    transport = Mock(return_value=(wire, {"http_status": 200, "query_attempted": True}))
    first = run_live_trends_graph(["career"], "US", "2026-09", "2026-10", SecretStr("secret-1"), graph=transport)
    second = run_live_trends_graph(["career"], "US", "2026-09", "2026-10", SecretStr("secret-2"), graph=transport)
    assert first["cached"] is False
    assert second["cached"] is True
    assert transport.call_count == 1
    assert "secret-1" not in json.dumps(second) and "secret-2" not in json.dumps(second)


def test_workspace_single_and_multi_term_live_trends_and_missing_key(monkeypatch):
    wire_single = {"lines": [{"term": "yapay zeka", "points": make_daily_points(date(2026, 9, 1), [10 + i for i in range(21)])}]}
    wire_multi = {
        "lines": [
            {"term": "python", "points": make_daily_points(date(2026, 9, 1), [50 + i for i in range(14)])},
            {"term": "rust", "points": make_daily_points(date(2026, 9, 1), [20 + i for i in range(14)])},
        ],
    }
    mock_graph = Mock(side_effect=[
        (wire_single, {"http_status": 200, "query_attempted": True}),
        (wire_multi, {"http_status": 200, "query_attempted": True}),
    ])
    monkeypatch.setattr("app.trends_preview.single_graph", mock_graph)

    # Missing key state
    with workspace_client(api_key=None) as no_key:
        caps = no_key.get(ROOT + "/capabilities", headers=LOCAL).json()
        assert caps["trends_api_configured"] is False
        scope = {"source": "trends", "term": "yapay zeka", "start": "2026-09", "end": "2026-10", "geography": "TR"}
        current, owner = create_draft(no_key, scope)
        assert current["access"] == "trends_not_configured"
        blocked = no_key.post(ROOT + "/runs", json={"draft_id": current["id"], "version": current["version"], "permission": True}, headers=owner)
        assert blocked.status_code == 403 and blocked.json()["code"] == "trends_not_configured"
        mock_graph.assert_not_called()

    # Live key configured: single-term + multi-term comparison in one session without one-shot exhaustion
    with workspace_client(api_key="test-live-key") as live:
        caps = live.get(ROOT + "/capabilities", headers=LOCAL).json()
        assert caps["trends_api_configured"] is True

        single_scope = {"source": "trends", "term": "yapay zeka", "start": "2026-09", "end": "2026-10", "geography": "TR"}
        d1, owner = create_draft(live, single_scope)
        assert d1["access"] == "ready" and d1["fictional"] is False
        r1 = wait_run(live, live.post(ROOT + "/runs", json={"draft_id": d1["id"], "version": d1["version"], "permission": True}, headers=owner).json(), owner)
        assert r1["status"] == "completed"
        assert r1["result"]["kind"] == "trends"
        assert len(r1["result"]["data"]["series"][0]["points"]) == 21
        assert r1["analysis"]["unit"] == "trends_api_index"
        assert r1["analysis"]["series"][0]["windows"] is not None
        assert "test-live-key" not in json.dumps(r1)

        multi_scope = {"source": "trends", "term": "python", "second_term": "rust", "start": "2026-09", "end": "2026-10", "geography": "worldwide"}
        d2, _ = create_draft(live, multi_scope, owner)
        r2 = wait_run(live, live.post(ROOT + "/runs", json={"draft_id": d2["id"], "version": d2["version"], "permission": True}, headers=owner).json(), owner)
        assert r2["status"] == "completed"
        assert r2["result"]["data"]["terms"] == ["python", "rust"]
        assert r2["analysis"]["aligned"]["days"] == 14
        runs = live.get(ROOT + "/runs", headers=owner).json()["runs"]
        assert runs[0]["term"] == "python / rust"
        assert mock_graph.call_count == 2
        # Verify worldwide omits restrictions_geo in SDK call
        assert "restrictions_geo" not in mock_graph.call_args_list[1].kwargs


def test_workspace_wiki_trends_cross_source_end_to_end(monkeypatch):
    start_day = date(2026, 9, 1)
    wiki_points = [{"date": (start_day + timedelta(days=i)).isoformat(), "value": 100 + i * 10, "status": "observed"} for i in range(16)]
    resolved = {
        "slots": [{"field": "title", "requested_title": "Yapay zekâ", "status": "resolved",
                   "article": {"title": "Yapay zekâ", "requested_title": "Yapay zekâ", "page_id": 77,
                               "article_url": "https://tr.wikipedia.org/wiki/Yapay_zek%C3%A2"}}],
        "articles": [{"title": "Yapay zekâ", "requested_title": "Yapay zekâ", "page_id": 77,
                      "article_url": "https://tr.wikipedia.org/wiki/Yapay_zek%C3%A2"}],
        "resolved_at": "2026-11-22T12:00:00+00:00",
    }
    wiki_result = {
        "source": "wikimedia_analytics", "measurement": "article_pageviews", "edition": "tr",
        "start": "2026-09-01", "end": "2026-09-16", "access": "all-access", "agent": "user",
        "api_url": "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/tr.wikipedia/all-access/user/Yapay_zek%C3%A2/daily/2026090100/2026091600",
        "title": "Yapay zekâ", "requested_title": "Yapay zekâ", "page_id": 77,
        "article_url": "https://tr.wikipedia.org/wiki/Yapay_zek%C3%A2",
        "points": wiki_points,
        "summary": {"total": sum(p["value"] for p in wiki_points), "observed_days": 16, "missing_days": 0,
                    "peak_views": wiki_points[-1]["value"], "peak_day": "2026-09-16", "peak_ties": 1},
    }
    trends_wire = {"lines": [{"term": "yapay zeka", "points": make_daily_points(start_day, [10 + i * 3 for i in range(16)])}]}
    monkeypatch.setattr("app.api.v1.research_workspace.resolve_wiki_choices", Mock(return_value=resolved))
    monkeypatch.setattr("app.api.v1.research_workspace.run_wiki_pageviews", Mock(return_value=wiki_result))
    monkeypatch.setattr("app.trends_preview.single_graph", Mock(return_value=(trends_wire, {"http_status": 200, "query_attempted": True})))

    scope = {
        "source": "wiki_trends",
        "wiki": {"source": "wiki_pageviews", "edition": "tr", "title": "Yapay zekâ", "start": "2026-09-01", "end": "2026-09-16"},
        "term": "yapay zeka",
        "geography": "TR",
    }
    with workspace_client(api_key="test-cross-key") as live:
        d, owner = create_draft(live, scope)
        assert d["access"] == "ready"
        # Must preview wiki and confirm mapping before running
        assert live.post(ROOT + "/runs", json={"draft_id": d["id"], "version": d["version"], "permission": True, "mapping_confirmed": True}, headers=owner).json()["code"] == "cross_mapping_required"
        preview = live.post(f"{ROOT}/drafts/{d['id']}/wiki-preview", json={"version": d["version"]}, headers=owner)
        assert preview.status_code == 200
        run = wait_run(live, live.post(ROOT + "/runs", json={"draft_id": d["id"], "version": d["version"], "permission": True, "mapping_confirmed": True}, headers=owner).json(), owner)
        assert run["status"] == "completed"
        assert run["result"]["kind"] == "wiki_trends"
        data = run["result"]["data"]
        assert data["paired_days"] == 16
        assert data["direction"] == "same"
        assert data["directions"] == ["rising", "rising"]
        assert data["trends"]["term"] == "yapay zeka"
        assert "test-cross-key" not in json.dumps(run)


def test_load_local_trends_key_reads_env_safely(monkeypatch):
    monkeypatch.setenv("HISSIYAT_GOOGLE_TRENDS_API_KEY", "  local-dev-key-123  ")
    loaded = local_workspace.load_local_trends_key()
    assert loaded is not None and loaded.get_secret_value() == "local-dev-key-123"
    assert "local-dev-key-123" not in repr(loaded)


def test_normalize_trends_term_and_display_title_mapping():
    from pydantic import SecretStr
    from app.core.research_workspace import OfficialScope, WikiTrendsScope
    from app.core.trends_capabilities import normalize_trends_term, valid_term
    from app.trends_preview import clear_trends_cache, run_live_trends_graph

    assert normalize_trends_term("Avengers: Doomsday") == "Avengers Doomsday"
    assert normalize_trends_term("Ramayana: Part 1") == "Ramayana Part 1"
    assert normalize_trends_term("The Odyssey (2026 film)") == "The Odyssey"
    assert normalize_trends_term("Claude (AI)") == "Claude"
    assert normalize_trends_term("Yeraltı (dizi, 2026)") == "Yeraltı"
    assert normalize_trends_term("A / B — C | D; E") == "A B C D E"
    assert normalize_trends_term("/m/02mjmr") == "/m/02mjmr"

    for sample in ("Avengers: Doomsday", "Ramayana: Part 1", "The Odyssey (2026 film)"):
        assert valid_term(normalize_trends_term(sample))

    # OfficialScope and WikiTrendsScope preserve the original display label while validating normalized terms
    off = OfficialScope(source="trends", term="Avengers: Doomsday", start="2026-10", end="2026-11", geography="US")
    assert off.term == "Avengers: Doomsday"
    wt = WikiTrendsScope(
        source="wiki_trends",
        wiki={"source": "wiki_pageviews", "edition": "en", "title": "Avengers: Doomsday", "start": "2026-10-01", "end": "2026-10-20"},
        term="Avengers: Doomsday",
        geography="US",
    )
    assert wt.term == "Avengers: Doomsday"

    # run_live_trends_graph sends normalized terms to Google Trends and maps series back to original display topics
    clear_trends_cache()
    sent_params: list[dict] = []

    def fake_graph(_key, **params):
        sent_params.append(dict(params))
        raw_terms = params["terms"] if isinstance(params["terms"], list) else [params["terms"]]
        return {
            "lines": [
                {
                    "term": qterm,
                    "points": [
                        {"date": "2026-10-01", "value": 42.0, "isPartial": False},
                        {"date": "2026-10-02", "value": 88.0, "isPartial": False},
                    ],
                }
                for qterm in raw_terms
            ]
        }, {"http_status": 200}

    display_terms = ["Avengers: Doomsday", "Ramayana: Part 1", "The Odyssey (2026 film)"]
    res = run_live_trends_graph(
        display_terms,
        "worldwide",
        "2026-10",
        "2026-11",
        SecretStr("test-key"),
        graph=fake_graph,
    )
    assert sent_params[0]["terms"] == ["Avengers Doomsday", "Ramayana Part 1", "The Odyssey"]
    assert res["terms"] == display_terms
    assert res["term"] == "Avengers: Doomsday"
    assert [s["term"] for s in res["series"]] == display_terms
    assert res["cached"] is False

    # Warm cache hit also preserves original display terms
    res_cached = run_live_trends_graph(
        display_terms,
        "worldwide",
        "2026-10",
        "2026-11",
        SecretStr("test-key"),
        graph=fake_graph,
    )
    assert res_cached["cached"] is True
    assert res_cached["terms"] == display_terms
    assert [s["term"] for s in res_cached["series"]] == display_terms
    assert len(sent_params) == 1
