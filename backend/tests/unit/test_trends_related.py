import json
from time import sleep
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.trends_related import RelatedApproval, RelatedScope, TopQueriesContract, project_top_queries
from app.main import create_app

ROOT = "/api/v1/local/workspace/"
LOCAL = {"X-Hissiyat-Local-Research": "1"}
SCOPE = {"source": "trends_related", "term": "career"}
CONTRACT = TopQueriesContract(term_field="fixture_seed", rows_field="fixture_rows", query_field="fixture_query",
                              ordering="provider_ranked", display="local_catalog_matches")
PAYLOAD = {"fixture_seed": "career", "fixture_rows": [
    {"fixture_query": "fictional unreviewed marker", "fictional_value": 98765},
    {"fixture_query": "Job   Search"}, {"fixture_query": "career planning"},
]}


def local_client(transport=None, *, approval=True, environment="development"):
    settings = Settings(_env_file=None, environment=environment, local_research="1", local_interpretation="1",
                        google_trends_api_key="fictional.key")
    grant = RelatedApproval(RelatedScope.model_validate(SCOPE), CONTRACT, "fictional-profile", 10,
                            fixture_transport=transport) if approval else None
    app = create_app(settings, workspace_related_approval=grant)
    return TestClient(app, base_url="http://127.0.0.1:8058", client=("127.0.0.1", 8200))


def draft(client, scope):
    created = client.post(ROOT + "drafts", headers=LOCAL, json={"source": scope["source"]})
    headers = {**LOCAL, "X-Hissiyat-Workspace-Session": created.headers["X-Hissiyat-Workspace-Session"]}
    url = ROOT + "drafts/" + created.json()["id"]
    return client.patch(url, headers=headers, json={"version": 1, "scope": scope}).json(), headers


def start(client, scope, headers):
    return client.post(ROOT + "runs", headers=headers,
                       json={"draft_id": scope["id"], "version": scope["version"], "permission": True})


def wait(client, run, headers):
    for _ in range(50):
        result = client.get(ROOT + "runs/" + run["id"], headers=headers).json()
        if result["status"] != "running":
            return result
        sleep(.01)
    pytest.fail("Related query fixture did not finish")


def test_provider_ranked_queries_are_returned_without_toy_filter():
    assert project_top_queries(PAYLOAD, "career", CONTRACT) == {
        "term": "career", "reviewed_rows": 3,
        "matches": [
            {"query": "fictional unreviewed marker", "rank": 1},
            {"query": "Job Search", "rank": 2},
            {"query": "career planning", "rank": 3},
        ],
    }
    live_payload = {"term": "yapay zeka", "items": [{"title": "yapay zeka araçları", "value": 100}, {"title": "chatgpt", "value": 85}]}
    assert project_top_queries(live_payload, "yapay zeka") == {
        "term": "yapay zeka", "reviewed_rows": 2,
        "matches": [
            {"query": "yapay zeka araçları", "rank": 1, "value": 100},
            {"query": "chatgpt", "rank": 2, "value": 85},
        ],
    }
    for payload in ({**PAYLOAD, "fixture_seed": "wrong"},
                    {**PAYLOAD, "fixture_rows": [None]},
                    {**PAYLOAD, "fixture_rows": [{"fixture_query": "one"}, {"fixture_query": "One"}]},
                    {**PAYLOAD, "fixture_rows": [{}] * 101}):
        with pytest.raises(ValueError):
            project_top_queries(payload, "career", CONTRACT)


def test_top_queries_live_and_fixture_session_history_and_v2_denial():
    transport = Mock(return_value=(PAYLOAD, {"http_status": 200}))
    with local_client(transport) as client:
        reviewed = client.post(ROOT + "trends-review", headers=LOCAL, json=SCOPE)
        assert reviewed.json()["access"] == "ready" and reviewed.json()["fictional"]
        assert not client.app.state.research_workspace.sessions
        assert client.post(ROOT + "trends-review", headers=LOCAL, json={**SCOPE, "geography": "TR"}).status_code == 400
        _, foreign = draft(client, {**SCOPE, "term": "jobs"})
        current, owner = draft(client, SCOPE)
        run = start(client, current, owner)
        assert run.status_code == 202
        result = wait(client, run.json(), owner)
        transport.assert_called_once_with("fictional.key", "getTopQueries", {"term": "career"})
        assert result["result"]["kind"] == "trends_related"
        assert result["result"]["data"]["source"] == "fictional_trends_research" and result["evidence"] == []
        assert len(result["result"]["data"]["matches"]) == 3
        assert "fictional.key" not in json.dumps(result)
        assert start(client, current, owner).json()["id"] == run.json()["id"]
        assert client.get(ROOT + "runs/" + result["id"], headers=foreign).status_code == 404
        history = client.get(ROOT + "runs", headers=owner).json()["runs"]
        assert history[0]["fictional"] and history[0]["term"] == "career"
        assert client.post(ROOT + "runs/" + result["id"] + "/interpretation", headers=owner,
                           json={"package_id": "1" * 32, "language": "en"}).status_code == 422


@pytest.mark.parametrize("status,code", [(401, "provider_auth_required"), (403, "provider_denied"),
                                          (429, "rate_limited"), (200, "invalid_response")])
def test_provider_failure_retains_no_rows_and_does_not_retry(status, code):
    transport = Mock(return_value=({"invalid": "private"} if status == 200 else None, {"http_status": status}))
    with local_client(transport) as client:
        current, headers = draft(client, SCOPE)
        run = wait(client, start(client, current, headers).json(), headers)
        assert run["status"] == "failed" and run["code"] == code and "result" not in run
        transport.assert_called_once()


def test_empty_matches_and_missing_key_use_different_states():
    transport = Mock(return_value=({"fixture_seed": "career", "fixture_rows": []}, {"http_status": 200}))
    with local_client(transport) as client:
        current, headers = draft(client, SCOPE)
        run = wait(client, start(client, current, headers).json(), headers)
        assert run["status"] == "insufficient" and run["result"]["data"]["matches"] == []
    settings = Settings(_env_file=None, environment="development", local_research="1", local_interpretation="1",
                        google_trends_api_key=None)
    with TestClient(create_app(settings), base_url="http://127.0.0.1:8058", client=("127.0.0.1", 8200)) as client:
        current, headers = draft(client, SCOPE)
        assert start(client, current, headers).json()["code"] == "trends_not_configured"
    with local_client(transport, environment="production") as client:
        assert client.post(ROOT + "trends-review", headers=LOCAL, json=SCOPE).status_code == 404
