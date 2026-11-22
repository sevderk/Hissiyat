from datetime import date
import json
import sys

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.trends_capabilities import CAPABILITIES, PlannedScope, build_operation
from app.core.trends_study import TrendsSimulationScope, documented_growth, simulate_trends_study
from app.main import create_app

BASE = "/api/v1/local/workspace/"
LOCAL = {"X-Hissiyat-Local-Research": "1"}
SCOPE = {"source": "trends", "term": "career", "geography": "TR", "start": "2025-01", "end": "2025-03"}


def sdk_fixture():
    def method(name, parameter, repeated=False):
        return {"id": "trends." + name, "path": "fixture/" + name, "httpMethod": "GET",
                "parameters": {parameter: {"type": "string", "location": "query", "required": True, "repeated": repeated}}}
    return {"rootUrl": "https://trends.googleapis.com/", "servicePath": "", "name": "trends", "version": "v1beta",
            "discoveryVersion": "v1", "id": "trends:v1beta", "baseUrl": "https://trends.googleapis.com/",
            "methods": {item: method(item, arg, True if item in ("getGraph", "getGraphAverages") else False)
                        for item, arg in (("getGraph", "terms"), ("getGraphAverages", "terms"),
                                          ("getTopQueries", "term"), ("getRisingQueries", "term"),
                                          ("getTopTopics", "term"), ("getRisingTopics", "term"))},
            "resources": {"regions": {"methods": {"list": method("regions.list", "term")}}}}


@pytest.mark.parametrize("mode", ["series", "comparison", "geography", "top_queries", "rising_queries", "top_topics", "rising_topics"])
def test_documented_request_builds_with_official_sdk_and_fictional_discovery(mode):
    from googleapiclient.discovery import build_from_document
    from urllib.parse import parse_qs, urlsplit

    terms = ["alpha", "beta"] if mode == "comparison" else ["/m/02mjmr"]
    service = build_from_document(json.dumps(sdk_fixture()), developerKey="fictional.key")
    method, parameters = PlannedScope(mode=mode, terms=terms).sdk_request(date(2026, 11, 20))
    request = build_operation(service, method, parameters)
    assert urlsplit(request.uri).hostname == "trends.googleapis.com"
    assert parse_qs(urlsplit(request.uri).query)["terms" if mode in {"series", "comparison"} else "term"] == terms


def test_exact_graph_filters_and_live_capabilities():
    method, parameters = PlannedScope(mode="series", terms=["career"], geography="TR", start_month="2025-01",
                                    end_month="2025-03", property="news", category="0-3").sdk_request(date(2026, 11, 20))
    assert (method, parameters) == ("getGraph", {"terms": "career", "restrictions_geo": "TR",
        "restrictions_startDate": "2025-01", "restrictions_endDate": "2025-03",
        "restrictions_property": "news", "restrictions_category": "0-3"})
    comp_method, comp_params = PlannedScope(mode="comparison", terms=["one", "two"], geography="worldwide").sdk_request(date(2026, 11, 20))
    assert (comp_method, comp_params) == ("getGraph", {"terms": ["one", "two"]})
    with pytest.raises(ValueError, match="unsupported_trends_method"):
        build_operation(None, "delete", {})
    assert CAPABILITIES["series"].allow_live and CAPABILITIES["comparison"].allow_live
    assert not CAPABILITIES["historical_trending_searches"].allow_live


def test_growth_preserves_breakout_and_rejects_nonfinite_values():
    assert documented_growth(sys.float_info.max) == {"status": "breakout", "value": None}
    assert documented_growth(75) == {"status": "value", "value": 75}
    for invalid in (True, -1, "breakout", float("inf"), float("nan")):
        with pytest.raises(ValueError, match="invalid_growth_value"):
            documented_growth(invalid)


def test_daily_and_historical_rankings_are_distinct_fixtures():
    graph = TrendsSimulationScope(source="trends_simulation", mode="historical_daily_interest", terms=["career"],
                                  geography="TR", start_month="2024-02", end_month="2024-02")
    assert len(simulate_trends_study(graph)["points"]) == 29
    ranking = TrendsSimulationScope(source="trends_simulation", mode="historical_trending_searches", terms=[],
                                    geography="TR", day="2024-02-29")
    result = simulate_trends_study(ranking)
    assert result["method"] is None and result["measurement"] == "fictional_rank"
    assert "points" not in result and len(result["rows"]) == 3
    with pytest.raises(ValueError):
        TrendsSimulationScope.model_validate({**ranking.model_dump(), "day": "2024-02-30"})


def test_simulation_and_preflight_do_not_consume_permit_or_create_empirical_evidence(monkeypatch):
    from app import trends_preview

    def forbidden(*args, **kwargs):
        pytest.fail("unexpected provider operation")

    monkeypatch.setattr(trends_preview, "_single_operation", forbidden)
    app = create_app(Settings(_env_file=None, local_research="1", local_interpretation="1",
                              environment="development", google_trends_api_key="fictional.key"))
    with TestClient(app, base_url="http://127.0.0.1:8058", client=("127.0.0.1", 50000)) as client:
        reviewed = client.post(BASE + "trends-review", headers=LOCAL, json=SCOPE)
        assert reviewed.json() == {"access": "ready", "fictional": False,
                                  "credential_configured": True, "scope_approved": True, "summary_reviewed": True}
        assert not app.state.research_workspace.sessions
        assert client.post(BASE + "trends-review", headers=LOCAL, json={**SCOPE, "method": "getTopQueries"}).status_code == 400
        draft = client.post(BASE + "drafts", headers=LOCAL, json={"source": "trends_simulation"})
        headers = {**LOCAL, "X-Hissiyat-Workspace-Session": draft.headers["X-Hissiyat-Workspace-Session"]}
        draft = draft.json()
        scope = {"source": "trends_simulation", "mode": "rising_queries", "terms": ["career"]}
        draft = client.patch(BASE + "drafts/" + draft["id"], headers=headers,
                             json={"version": 1, "scope": scope}).json()
        assert draft["fictional"]
        request = {"draft_id": draft["id"], "version": draft["version"], "permission": True}
        run = client.post(BASE + "runs", headers=headers, json=request).json()
        result = client.get(BASE + "runs/" + run["id"], headers=headers).json()
        assert result["permission"] == "fictional_local" and result["evidence"] == []
        assert result["result"]["data"]["rows"][0]["status"] == "breakout"
        assert client.get(BASE + "runs/" + run["id"], headers=LOCAL).status_code == 404
        assert client.post(BASE + "runs", headers=headers, json=request).json()["id"] == run["id"]
        assert client.post(BASE + "runs/" + run["id"] + "/interpretation", headers=headers,
                           json={"package_id": "1" * 32, "language": "en"}).status_code == 422
    production = create_app(Settings(_env_file=None, environment="production", local_research="1"))
    with TestClient(production, base_url="http://127.0.0.1:8058", client=("127.0.0.1", 50000)) as client:
        assert client.post(BASE + "trends-review", headers=LOCAL, json=SCOPE).status_code == 404
