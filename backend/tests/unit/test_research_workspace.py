import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import Event
from time import sleep
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.core import research_workspace
from app.core.research_workspace import TrendsProfile, Workspace
from app.core.trends_research import SummaryContract
from app.main import create_app

ROOT = "/api/v1/local/workspace"
HEADER = "X-Hissiyat-Workspace-Session"
LOCAL = {"X-Hissiyat-Local-Research": "1"}
SCOPE = {"source": "trends", "term": "career", "start": "2026-09", "end": "2026-10", "geography": "TR"}
PERMIT = {"source": "google_trends", "mode": "topic", "query": "career", "start_date": "2026-09-01",
          "end_date": "2026-10-01", "geography": "TR"}
CONTRACT = {
    "geography": "geo", "cadence": "granularity", "date": "date", "value": "value", "status": "valueStatus",
    "statuses": {"fixture-observed": "observed", "fixture-suppressed": "suppressed"},
    "measurement": "consistently_scaled_search_interest", "display": "local_summary",
}
GRAPH = {"lines": [{"term": "career", "geo": "TR", "granularity": "daily", "points": [
    {"date": "2026-09-01", "value": 12, "valueStatus": "fixture-observed"},
    {"date": "2026-09-02", "value": None, "valueStatus": "fixture-suppressed"},
    {"date": "2026-09-03", "value": 0, "valueStatus": "fixture-observed"},
    {"date": "2026-09-04", "value": 67, "valueStatus": "fixture-observed"},
]}], "private": "fictional-secret"}


def client(transport=None, **settings):
    options = {"environment": "development", "local_research": "1", "local_interpretation": "1",
               "google_trends_api_key": "fixture-key", "google_trends_approved_request": json.dumps(PERMIT)}
    profile = TrendsProfile(SummaryContract.model_validate(CONTRACT), "fictional-profile") if transport else None
    application = create_app(Settings(_env_file=None, **(options | settings)),
                             workspace_profile=profile, workspace_fixture_transport=transport)
    return TestClient(application, base_url="http://127.0.0.1:8066", client=("127.0.0.1", 50000))


def draft(local, scope, headers=LOCAL):
    created = local.post(ROOT + "/drafts", json={"source": scope["source"]}, headers=headers)
    assert created.status_code == 201
    token = created.headers[HEADER]
    headers = {**LOCAL, HEADER: token}
    current = created.json()
    response = local.patch(f"{ROOT}/drafts/{current['id']}", json={"version": current["version"], "scope": scope}, headers=headers)
    assert response.status_code == 200
    return response.json(), headers


def start(local, current, headers, **extra):
    return local.post(ROOT + "/runs", json={"draft_id": current["id"], "version": current["version"],
                                            "permission": True, **extra}, headers=headers)


def read(local, run, headers):
    return local.get(f"{ROOT}/runs/{run['id']}", headers=headers)


def test_an_idle_session_is_removed_from_memory_without_another_request(monkeypatch):
    monkeypatch.setattr(research_workspace, "TTL", 0.01)

    async def expire():
        workspace = Workspace()
        token, session = workspace.create()
        assert workspace.sessions[token] is session
        await asyncio.sleep(0.03)
        assert token not in workspace.sessions

    asyncio.run(expire())


def wait(local, run, headers):
    for _ in range(100):
        data = read(local, run, headers).json()
        if data["status"] != "running":
            return data
        sleep(0.01)
    pytest.fail("run did not finish")


def csv_input(term, char):
    url = f"https://trends.google.com/trends/explore?date=2026-09-01%202026-10-31&geo=TR&q={term}"
    scope = {"source": "explore", "url": url, "term": term, "regions": ["TR"], "start": "2026-09-01",
             "end": "2026-10-31", "sha256": char * 64}
    first = {"date": "2026-09-01", "value": 20, "periods": 1}
    last = {"date": "2026-09-03", "value": 60, "periods": 1}
    summary = {"source": "csv", "url": url, "region": "TR", "mode": "topic", "sha256": scope["sha256"], "interval": "daily",
               "observations": 3, "observed": 2, "missing": 0, "suppressed": 1, "ambiguous_zero": 0,
               "first_period": first["date"], "last_period": last["date"], "peak": last, "trough": first,
               "first": first, "last": last, "change": 40}
    points = [{"date": first["date"], "value": 20, "status": "observed"},
              {"date": "2026-09-02", "value": None, "status": "suppressed"},
              {"date": last["date"], "value": 60, "status": "observed"}]
    return scope, {"series": [{"region": "TR", "points": points}], "summaries": [summary]}


def test_csv_runs_reopen_without_replacing_evidence_and_require_ownership(monkeypatch):
    model = Mock()
    monkeypatch.setattr("app.api.v1.research_workspace.generate_interpretation", model)
    with client() as local:
        one, sample = csv_input("one", "a")
        first, owner = draft(local, one)
        started = start(local, first, owner, csv=sample)
        assert started.status_code == 202
        result = wait(local, started.json(), owner)
        assert result["status"] == "completed"
        assert result["result"]["data"]["series"][0]["points"][1]["status"] == "suppressed"
        duplicate = start(local, first, owner, csv=sample)
        assert duplicate.status_code == 200 and duplicate.json() == result
        second_scope, second_file = csv_input("two", "b")
        second, _ = draft(local, second_scope, owner)
        second_run = wait(local, start(local, second, owner, csv=second_file).json(), owner)
        assert second_run["id"] != result["id"]
        assert read(local, result, owner).json() == result
        assert read(local, result, LOCAL).status_code == 404
        _, other = draft(local, one)
        assert read(local, result, other).status_code == 404
        assert local.get(ROOT + "/runs", headers=other).json() == {"runs": []}
        endpoint = f"{ROOT}/runs/{second_run['id']}/interpretation"
        response = local.post(endpoint, headers=owner, json={"package_id": result["evidence"][0]["package_id"], "language": "tr"})
        assert response.status_code == 409 and response.json()["code"] == "evidence_expired"
        model.assert_not_called()
        assert len(local.get(ROOT + "/runs", headers=owner).json()["runs"]) == 2
        assert local.delete(f"{ROOT}/runs/{result['id']}", headers=owner).status_code == 200
        assert read(local, result, owner).status_code == 404
        assert start(local, first, owner, csv=sample).status_code == 404


def test_model_disabled_is_explicit_and_never_contacts_a_running_model(monkeypatch):
    status = Mock(return_value="ready")
    generator = Mock()
    monkeypatch.setattr("app.api.v1.local_interpretation.model_status", status)
    monkeypatch.setattr("app.api.v1.research_workspace.generate_interpretation", generator)
    monkeypatch.setattr("app.api.v1.local_interpretation.generate_interpretation", generator)
    with client(local_interpretation_model_disabled=True) as local:
        assert local.get("/api/v1/local/interpretation/status", headers=LOCAL).json()["status"] == "model_disabled"
        package = local.get(ROOT + "/cases/polis", headers=LOCAL).json()
        case = {"package_id": package["package_id"], "language": "tr"}
        assert local.post(ROOT + "/cases/polis/interpretation", json=case, headers=LOCAL).json() == {"code": "model_disabled"}
        legacy = local.post("/api/v1/local/evidence", json={"source": "polis_case"}, headers=LOCAL).json()
        assert local.post("/api/v1/local/interpretation", headers=LOCAL,
                          json={**case, "package_id": legacy["package_id"]}).json() == {"code": "model_disabled"}
        scope, sample = csv_input("disabled", "a")
        document, owner = draft(local, scope)
        run = wait(local, start(local, document, owner, csv=sample).json(), owner)
        assert local.post(f"{ROOT}/runs/{run['id']}/interpretation", headers=owner,
                          json={**case, "package_id": run["evidence"][0]["package_id"]}).json() == {"code": "model_disabled"}
    generator.assert_not_called()
    status.assert_not_called()


def test_fixed_polis_case_cannot_be_replaced_by_another_evidence_package(monkeypatch):
    def choose(messages, schema, port):
        return {name: item["enum"][0] for name, item in schema["properties"].items()}

    generator = Mock(side_effect=choose)
    monkeypatch.setattr("app.core.local_interpretation.request_model", generator)
    with client() as local:
        endpoint = ROOT + "/cases/polis"
        package = local.get(endpoint, headers=LOCAL).json()
        other = local.post("/api/v1/local/evidence", headers=LOCAL,
                           json={"source": "historical", "question": "wages"}).json()
        assert local.get(endpoint, headers=LOCAL).json() == package
        wrong = local.post(endpoint + "/interpretation", headers=LOCAL,
                           json={"package_id": other["package_id"], "language": "tr"})
        assert wrong.status_code == 409
        generator.assert_not_called()
        correct = local.post(endpoint + "/interpretation", headers=LOCAL,
                             json={"package_id": package["package_id"], "language": "tr"})
        assert correct.status_code == 200
        assert correct.json()["evidence_package"] == package
        assert next(f["values"] for f in package["facts"] if f["metric"] == "polis_votes") == {
            "statement": 92, "agree": 224, "disagree": 54, "pass": 37, "responses": 315,
        }
        generator.assert_called_once()


def test_simulation_uses_isolated_b2_runs_and_preserves_known_samples(monkeypatch):
    remote = Mock(side_effect=AssertionError("Provider access not allowed in the lab"))
    monkeypatch.setattr("app.core.research.fetch_lemmy", remote)
    generator = Mock()
    monkeypatch.setattr("app.api.v1.research_workspace.generate_interpretation", generator)
    with client() as local:
        owner = LOCAL
        runs = []
        for term, content, count in (("public gardens", "mixed", 0), ("community services", "posts", 6),
                                     ("community services", "mixed", 16)):
            document, owner = draft(local, {"source": "simulation", "term": term, "content": content}, owner)
            response = start(local, document, owner)
            assert response.status_code == 202
            run = wait(local, response.json(), owner)
            assert run["result"]["kind"] == "simulation"
            assert len(run["result"]["data"]["records"]) == count
            assert run["evidence"][0]["fictional"] is True
            runs.append(run)
        assert len(set(run["id"] for run in runs)) == 3
        empty, _, mixed = runs
        route = f"{ROOT}/runs/{mixed['id']}/interpretation"
        sample = {"package_id": empty["evidence"][0]["package_id"], "language": "tr"}
        assert local.post(route, headers=owner, json=sample).status_code == 409
        assert local.post(f"{ROOT}/runs/{empty['id']}/interpretation", headers=owner, json=sample).json() == {"code": "no_matching_evidence"}
        assert read(local, mixed, LOCAL).status_code == 404
    remote.assert_not_called()
    generator.assert_not_called()


def test_validation_and_expiry_do_not_leak_scope_or_replace_results():
    with client() as local:
        one, sample = csv_input("one", "a")
        current, owner = draft(local, one)
        assert start(local, current, owner, permission=False, csv=sample).status_code == 400
        assert start(local, current, owner).json()["code"] == "file_required"
        bad = deepcopy(sample)
        bad["summaries"][0]["sha256"] = "b" * 64
        assert start(local, current, owner, csv=bad).json()["code"] == "csv_file_changed"
        changed = local.patch(f"{ROOT}/drafts/{current['id']}", headers=owner,
                              json={"version": current["version"], "scope": {**one, "term": "other"}})
        assert changed.status_code == 400
        started = start(local, current, owner, csv=sample)
        result = wait(local, started.json(), owner)
        local.app.state.research_workspace.sessions[owner[HEADER]].expires_at = 0
        assert read(local, result, owner).status_code == 404
        assert local.get(ROOT + "/runs", headers=owner).json() == {"runs": []}


def test_a_draft_change_never_reinterprets_a_stale_execution_intent():
    with client() as local:
        scope, sample = csv_input("one", "a")
        current, owner = draft(local, scope)
        first = wait(local, start(local, current, owner, csv=sample).json(), owner)
        revised, next_sample = csv_input("two", "b")
        changed = local.patch(f"{ROOT}/drafts/{current['id']}", headers=owner,
                              json={"version": current["version"], "scope": revised}).json()
        assert changed["version"] == current["version"] + 1
        assert start(local, current, owner, csv=sample).json()["code"] == "draft_changed"
        second = wait(local, start(local, changed, owner, csv=next_sample).json(), owner)
        assert second["scope"]["term"] == "two"
        assert read(local, first, owner).json() == first


@pytest.mark.parametrize("http,code", [(401, "provider_auth_required"), (403, "provider_denied")])
def test_google_denial_is_distinct_from_the_local_scope_gate(http, code):
    graph = Mock(return_value=(None, {"http_status": http, "reason": "request_http_error"}))
    with client(graph) as local:
        current, owner = draft(local, SCOPE)
        result = wait(local, start(local, current, owner).json(), owner)
        assert result["status"] == "failed" and result["code"] == code
        assert "evidence" not in result
        graph.assert_called_once()
        fresh, _ = draft(local, SCOPE, owner)
        assert start(local, fresh, owner).json()["code"] == "approval_required"
        graph.assert_called_once()


def test_real_api_without_reviewed_profile_never_spends_approval(monkeypatch):
    graph = Mock()
    monkeypatch.setattr("app.trends_preview.single_graph", graph)
    with client() as local:
        current, owner = draft(local, SCOPE)
        assert current["access"] == "pending_live_acceptance"
        reply = start(local, current, owner)
        assert reply.status_code == 403 and reply.json()["code"] == "pending_live_acceptance"
        assert local.app.state.approved_research is not None
        graph.assert_not_called()


def test_unknown_measurement_cannot_form_a_reviewed_contract():
    with pytest.raises(ValidationError):
        SummaryContract.model_validate({**CONTRACT, "measurement": "explore_relative_index"})


@pytest.mark.parametrize("change", [None, "region", "date", "status", "metadata"])
def test_api_profile_uses_strict_adapter_and_consumes_once(change):
    payload = deepcopy(GRAPH)
    line = payload["lines"][0]
    if change == "region":
        line["geo"] = "GB"
    if change == "date":
        line["points"][1]["date"] = "2026-09-06"
    if change == "status":
        line["points"][1]["valueStatus"] = "unknown"
    if change == "metadata":
        line.pop("granularity")
    graph = Mock(return_value=(payload, {"http_status": 200}))
    with client(graph) as local:
        other, denied = draft(local, {**SCOPE, "term": "jobs"})
        assert start(local, other, denied).json()["code"] == "approval_required"
        graph.assert_not_called()
        current, owner = draft(local, SCOPE, denied)
        assert current["access"] == "ready"
        with ThreadPoolExecutor(2) as pool:
            requests = [pool.submit(start, local, current, owner) for _ in range(2)]
            replies = [request.result() for request in requests]
        assert {reply.status_code for reply in replies} == {200, 202}
        assert replies[0].json()["id"] == replies[1].json()["id"]
        response = wait(local, replies[0].json(), owner)
        graph.assert_called_once_with("fixture-key", terms="career", restrictions_geo="TR",
                                      restrictions_startDate="2026-09", restrictions_endDate="2026-10")
        if change:
            assert response["status"] == "failed" and response["code"] == "invalid_response"
            assert "evidence" not in response
        else:
            result = response["result"]["data"]
            assert result["source"] == "fictional_trends_research"
            assert result["summary"]["suppressed"] == result["summary"]["ambiguous_zero"] == 1
            assert result["summary"]["cadence"] == "daily"
            assert "points" not in result and "fixture-key" not in json.dumps(response)
            denied_interpretation = local.post(f"{ROOT}/runs/{response['id']}/interpretation", headers=owner,
                                               json={"language": "en", "package_id": response["evidence"][0]["package_id"]})
            assert denied_interpretation.json() == {"code": "interpretation_not_supported"}
        assert local.app.state.approved_research is None


def test_cancel_drops_late_results_without_reopening_the_api_permit():
    finished = Event()
    entered = Event()

    def hold(*args, **kwargs):
        entered.set()
        assert finished.wait(4)
        return GRAPH, {"http_status": 200}

    transport = Mock(side_effect=hold)
    with client(transport) as local:
        current, owner = draft(local, SCOPE)
        run = start(local, current, owner).json()
        assert entered.wait(3)
        try:
            stopped = local.post(f"{ROOT}/runs/{run['id']}/cancel", headers=owner)
            assert stopped.json()["status"] == "cancelled"
        finally:
            finished.set()
        for _ in range(100):
            if not local.app.state.research_workspace.sessions[owner[HEADER]].tasks:
                break
            sleep(0.015)
        assert "result" not in read(local, run, owner).json()
        assert start(local, current, owner).json()["id"] == run["id"]
        assert local.app.state.approved_research is None
        transport.assert_called_once()


def test_production_and_foreign_origin_have_no_workspace_access():
    with client(environment="production") as production:
        assert production.get(ROOT + "/runs", headers=LOCAL).status_code == 404
    with client() as local:
        assert local.post(ROOT + "/drafts", json={"source": "explore"},
                          headers={**LOCAL, "Origin": "https://invalid.example"}).status_code == 404
