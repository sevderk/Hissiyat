import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import date, timedelta
from threading import Event
from time import monotonic, sleep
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


def test_wiki_comparison_requires_confirmed_version_and_caches_resolution(monkeypatch):
    resolve = Mock(return_value={"articles": [{"page_id": 1}, {"page_id": 2}], "resolved_at": "2025-10-31T00:00:00+00:00"})
    monkeypatch.setattr("app.api.v1.research_workspace.resolve_wiki_choices", resolve)
    scope = {"source": "wiki_pageviews", "edition": "tr", "title": "Fictional one", "second_title": "Fictional two",
             "start": "2025-10-01", "end": "2025-10-31"}
    with client() as local:
        current, headers = draft(local, scope)
        endpoint = f"{ROOT}/drafts/{current['id']}/wiki-preview"
        assert start(local, current, headers).json()["code"] == "wiki_preview_required"
        assert local.post(endpoint, json={"version": current["version"]}, headers=LOCAL).status_code == 404
        for _ in range(2):
            assert local.post(endpoint, json={"version": current["version"]}, headers=headers).status_code == 200
        resolve.assert_called_once()
        changed = local.patch(f"{ROOT}/drafts/{current['id']}", json={
            "version": current["version"], "scope": scope | {"end": "2025-10-30"}}, headers=headers).json()
        assert start(local, changed, headers).json()["code"] == "wiki_preview_required"


def test_wiki_candidate_is_selected_per_field_without_more_provider_lookups(monkeypatch):
    driver = {"title": "George Russell (racing driver)", "requested_title": "George Russell", "page_id": 1}
    another = {"title": "Another George Russell", "requested_title": "George Russell", "page_id": 3}
    teammate = {"title": "Kimi Antonelli", "requested_title": "Kimi Antonelli", "page_id": 2}
    resolved = {"slots": [
        {"field": "title", "requested_title": driver["requested_title"], "status": "choice_required",
         "reason": "wiki_disambiguation", "candidates": [driver, another]},
        {"field": "second_title", "requested_title": teammate["requested_title"], "status": "resolved", "article": teammate},
    ], "articles": [], "resolved_at": "2026-11-21T00:00:00Z"}
    resolve = Mock(return_value=resolved)
    data = {**resolved, "articles": [dict(article, points=[]) for article in (driver, teammate)]}
    views = Mock(return_value=data)
    monkeypatch.setattr("app.api.v1.research_workspace.resolve_wiki_choices", resolve)
    monkeypatch.setattr("app.api.v1.research_workspace.run_wiki_pageviews", views)
    scope = {"source": "wiki_pageviews", "edition": "en", "title": "George Russell", "second_title": "Kimi Antonelli",
             "start": "2026-10-01", "end": "2026-11-01"}
    with client() as local:
        current, headers = draft(local, scope)
        path = f"{ROOT}/drafts/{current['id']}/wiki-preview"
        payload = {"version": current["version"]}
        assert local.post(path, json=payload | {"selection": {"title": 1}}, headers=headers).status_code == 409
        assert local.post(path, json=payload, headers=headers).json() == resolved
        assert start(local, current, headers).json()["code"] == "wiki_preview_required"
        assert local.post(path, json=payload | {"selection": {"second_title": 1}}, headers=headers).status_code == 422
        assert local.post(path, json=payload | {"selection": {"title": 2}}, headers=headers).status_code == 422
        picked = local.post(path, json=payload | {"selection": {"title": 1}}, headers=headers).json()
        assert picked["articles"] == [driver, teammate]
        assert local.post(path, json=payload, headers=headers).json() == resolved
        run = wait(local, start(local, current, headers).json(), headers)
        assert run["result"]["kind"] == "wiki_comparison"
        assert run["scope"]["question"] is None
        assert local.get(ROOT + "/runs", headers=headers).json()["runs"][0]["term"] == "George Russell (racing driver) / Kimi Antonelli"
        resolve.assert_called_once()
        assert views.call_args.args[1]["articles"] == [driver, teammate]
        assert local.post(path, json=payload | {"selection": {"title": 3}}, headers=headers).status_code == 409
        updated = local.patch(path.removesuffix("/wiki-preview"), headers=headers, json={
            "version": current["version"], "scope": scope | {"edition": "tr"},
        }).json()
        assert local.post(path, json={"version": updated["version"], "selection": {"title": 1}}, headers=headers).status_code == 409
        assert start(local, updated, headers).json()["code"] == "wiki_preview_required"


def test_wiki_single_requires_a_verified_article_but_no_question(monkeypatch):
    article = {"title": "İstanbul", "requested_title": "İstanbul", "page_id": 1}
    resolved = {"slots": [{"field": "title", "status": "resolved", "article": article}], "articles": [article],
                "resolved_at": "2025-10-31T00:00:00Z"}
    monkeypatch.setattr("app.api.v1.research_workspace.resolve_wiki_choices", Mock(return_value=resolved))
    monkeypatch.setattr("app.api.v1.research_workspace.run_wiki_pageviews", Mock(return_value=article | {"points": []}))
    with client() as local:
        current, headers = draft(local, {"source": "wiki_pageviews", "edition": "tr", "title": "İstanbul",
                                         "start": "2025-10-01", "end": "2025-10-31"})
        assert start(local, current, headers).json()["code"] == "wiki_preview_required"
        response = local.post(f"{ROOT}/drafts/{current['id']}/wiki-preview", headers=headers,
                              json={"version": current["version"]})
        assert response.status_code == 200
        run = wait(local, start(local, current, headers).json(), headers)
        assert run["status"] == "completed" and run["scope"]["question"] is None
        assert run["result"]["data"]["title"] == "İstanbul"


def test_workspace_protocol_identifies_local_instance_without_a_session():
    with client() as first, client() as second:
        capability = first.get(ROOT + "/capabilities", headers=LOCAL)
        data = capability.json()
        assert capability.status_code == 200
        assert data["workspace_protocol"] == "research-workspace-v8"
        assert len(data["workspace_instance"]) == 32
        assert data == first.get(ROOT + "/capabilities", headers=LOCAL).json()
        assert data["workspace_instance"] != second.get(ROOT + "/capabilities", headers=LOCAL).json()["workspace_instance"]
        assert first.get(ROOT + "/capabilities").status_code == 404
        assert not first.app.state.research_workspace.sessions


def test_cross_run_requires_scope_confirmation_and_correct_csv(monkeypatch):
    from app.core.workspace_history import HISTORY_HEADER

    resolved = {"articles": [{"page_id": 1}], "resolved_at": "2026-09-01T00:00:00Z"}
    resolve = Mock(return_value=resolved)
    views = Mock(return_value={"points": [{"date": f"2026-09-0{day}", "value": day, "status": "observed"}
                                          for day in range(1, 4)]})
    monkeypatch.setattr("app.api.v1.research_workspace.resolve_wiki_choices", resolve)
    monkeypatch.setattr("app.api.v1.research_workspace.run_wiki_pageviews", views)
    explore, sample = csv_input("fictional", "a")
    scope = {"source": "wiki_explore",
             "wiki": {"source": "wiki_pageviews", "edition": "tr", "title": "Fictional article",
                      "start": "2026-09-01", "end": "2026-09-03"}, "explore": explore}
    with client() as local:
        current, headers = draft(local, scope)
        response = local.patch(f"{ROOT}/drafts/{current['id']}", headers=headers, json={"version": current["version"],
                               "scope": scope | {"wiki": scope["wiki"] | {"start": "2026-08-31"}}})
        assert response.json()["code"] == "cross_scope_mismatch"
        assert start(local, current, headers, csv=sample, mapping_confirmed=True).json()["code"] == "cross_mapping_required"
        resolve.assert_not_called()
        assert local.post(f"{ROOT}/drafts/{current['id']}/wiki-preview", headers=headers,
                          json={"version": current["version"]}).json() == resolved
        assert start(local, current, headers, csv=sample).json()["code"] == "cross_mapping_required"
        invalid = deepcopy(sample)
        invalid["summaries"][0]["sha256"] = "b" * 64
        assert start(local, current, headers, csv=invalid, mapping_confirmed=True).json()["code"] == "csv_file_changed"
        views.assert_not_called()
        run = wait(local, start(local, current, headers, csv=sample, mapping_confirmed=True).json(), headers)
        assert run["result"]["kind"] == "wiki_explore"
        assert run["result"]["data"]["paired_days"] == 2
        assert run["scope"]["question"] is None
        views.assert_called_once()
        save = local.post(f"{ROOT}/runs/{run['id']}/save", json={"permission": True},
                          headers=headers | {HISTORY_HEADER: "f" * 64})
        assert save.status_code == 503 and save.json()["code"] == "history_disabled"
        assert "saved_at" not in read(local, run, headers).json()

        wider = scope | {"wiki": scope["wiki"] | {"end": "2026-09-04"}}
        other, owner = draft(local, wider)
        assert local.post(f"{ROOT}/drafts/{other['id']}/wiki-preview", headers=owner,
                          json={"version": other["version"]}).status_code == 200
        outside = start(local, other, owner, csv=sample, mapping_confirmed=True)
        assert outside.status_code == 422 and outside.json()["code"] == "cross_csv_dates"
        views.assert_called_once()


@pytest.mark.parametrize(("provider_code", "expected"), [
    ("wiki_article_unsupported", "wiki_article_unsupported"),
    ("provider_unavailable", "wiki_provider_unavailable"),
])
def test_cross_wiki_identity_failure_is_independent_of_trends(monkeypatch, provider_code, expected):
    from app.core.research import ResearchError

    resolve = Mock(side_effect=ResearchError(provider_code, 422 if provider_code.startswith("wiki_") else 503))
    graph = Mock(side_effect=AssertionError("A cross-source run never uses the official Google API"))
    monkeypatch.setattr("app.api.v1.research_workspace.resolve_wiki_choices", resolve)
    monkeypatch.setattr("app.api.v1.research_workspace.run_workspace_trends", graph)
    explore, _ = csv_input("maç", "a")
    scope = {"source": "wiki_explore", "question": "maç",
             "wiki": {"source": "wiki_pageviews", "edition": "tr", "title": "Fictional article",
                      "start": "2026-09-01", "end": "2026-09-03"}, "explore": explore}
    with client() as local:
        current, headers = draft(local, scope)
        response = local.post(f"{ROOT}/drafts/{current['id']}/wiki-preview", headers=headers,
                              json={"version": current["version"]})
        assert response.json()["code"] == expected
        resolve.assert_called_once()
        graph.assert_not_called()


def test_explore_attested_geography_is_not_promoted_to_verified_evidence():
    browse, sample = csv_input("türkiye", "a")
    scope = browse | {"question": "türkiye", "geography_source": "owner_confirmed", "reference_kind": "reconstructed"}
    with client(workspace_persistence=True) as local:
        current, headers = draft(local, scope)
        wrong = wait(local, start(local, current, headers, csv=sample).json(), headers)
        assert wrong["code"] == "csv_scope_mismatch"
        updated, headers = draft(local, scope, headers)
        sample["summaries"][0].update(geography_source="owner_confirmed", reference_kind="reconstructed")
        run = wait(local, start(local, updated, headers, csv=sample).json(), headers)
        assert run["status"] == "completed" and run["evidence"] == []
        assert run["scope"]["geography_source"] == "owner_confirmed"
        from app.core.workspace_history import HISTORY_HEADER
        failure = local.post(f"{ROOT}/runs/{run['id']}/save", json={"permission": True},
                             headers=headers | {HISTORY_HEADER: "e" * 64})
        assert failure.status_code == 503 and failure.json()["code"] == "history_unavailable"
        assert "saved_at" not in read(local, run, headers).json()


def test_saved_history_reopens_in_a_fresh_workspace_and_owner_is_separate(monkeypatch):
    from app.core.workspace_history import HISTORY_HEADER, owner_hash

    key = "e" * 64
    records = {}

    def store(_database, owner, operation, run_id=None, run=None):
        if operation == "save":
            saved = {**run, "saved_at": run["created_at"]}
            records[(owner, run_id)] = saved
            return saved
        if operation == "read":
            return records.get((owner, run_id))
        if operation == "list":
            return [value for (stored_owner, _), value in records.items() if stored_owner == owner]
        return records.pop((owner, run_id), None) is not None

    monkeypatch.setattr("app.api.v1.research_workspace.history", store)
    explore, sample = csv_input("fictional", "a")
    with client(workspace_persistence=True) as initial:
        current, volatile = draft(initial, explore)
        run = wait(initial, start(initial, current, volatile, csv=sample).json(), volatile)
        path = f"{ROOT}/runs/{run['id']}"
        assert initial.post(path + "/save", json={"permission": False}, headers=volatile).status_code == 400
        assert initial.post(path + "/save", json={"permission": True},
                            headers=volatile | {HISTORY_HEADER: key}).status_code == 200
    with client(workspace_persistence=True) as restarted:
        saved_owner = LOCAL | {HISTORY_HEADER: key}
        assert restarted.get(path, headers=volatile).status_code == 404
        assert restarted.get(path, headers=LOCAL | {HISTORY_HEADER: "f" * 64}).status_code == 404
        assert restarted.get(path, headers=saved_owner).json()["id"] == run["id"]
        assert restarted.get(ROOT + "/runs", headers=saved_owner).json()["runs"][0]["saved_at"]
        evidence_path = path + "/insights/" + run["evidence"][0]["package_id"]
        assert restarted.get(evidence_path, headers=saved_owner).status_code == 200
        assert restarted.get(evidence_path + "/robustness", headers=saved_owner).status_code == 200
        assert restarted.get(evidence_path + "/robustness", headers=volatile).status_code == 404
        assert restarted.delete(path, headers=saved_owner).json() == {"deleted": True}
    assert (owner_hash(key), run["id"]) not in records


def test_recorded_graph_scope_releases_only_coverage_and_never_calls_provider(monkeypatch):
    live = Mock(side_effect=AssertionError("No provider call is allowed"))
    monkeypatch.setattr("app.api.v1.research_workspace.run_workspace_trends", live)
    with client(google_trends_api_key=None, google_trends_approved_request=None) as local:
        checked = local.post(ROOT + "/trends-review", headers=LOCAL, json=SCOPE)
        assert checked.status_code == 200
        assert checked.json() == {"access": "pending_live_acceptance", "fictional": False,
                                  "credential_configured": False, "scope_approved": False, "summary_reviewed": False,
                                  "recorded_summary": {"reference": "t2_graph_diagnostic", "point_count": 61}}
        other = local.post(ROOT + "/trends-review", headers=LOCAL, json={**SCOPE, "term": "education"})
        assert "recorded_summary" not in other.json()
        reversed_scope = local.post(ROOT + "/trends-review", headers=LOCAL, json={**SCOPE, "end": "2026-08"})
        assert reversed_scope.status_code == 400
        current, headers = draft(local, SCOPE)
        assert start(local, current, headers).json()["code"] == "pending_live_acceptance"
        live.assert_not_called()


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
    deadline = monotonic() + 5
    while monotonic() < deadline:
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


@pytest.mark.parametrize("reference_kind", ["relative", "csv_only"])
def test_new_csv_reference_kinds_keep_observed_dates_and_do_not_unlock_ai(reference_kind):
    from app.core.imported_evidence import CsvSummary, csv_evidence

    term = "fictional"
    scope, sample = csv_input(term, "a")
    url = "https://trends.google.com/explore?date=now+7-d&geo=TR&q=fictional" if reference_kind == "relative" else None
    scope.update(url=url, end="2026-09-03", reference_kind=reference_kind, geography_source="owner_confirmed")
    summary = sample["summaries"][0]
    summary.update(url=url, term=term, reference_kind=reference_kind, geography_source="owner_confirmed")
    with pytest.raises(ValueError, match="invalid_source"):
        csv_evidence(CsvSummary.model_validate(summary))

    with client() as local:
        current, owner = draft(local, scope)
        result = wait(local, start(local, current, owner, csv=sample).json(), owner)
        assert result["status"] == "completed" and result["evidence"] == []
        assert result["scope"]["url"] == url
        assert result["result"]["data"]["end"] == "2026-09-03"
        assert result["result"]["data"]["series"] == sample["series"]

        changed, owner = draft(local, scope | {"end": "2026-09-04"})
        rejected = wait(local, start(local, changed, owner, csv=sample).json(), owner)
        assert rejected["status"] == "failed" and rejected["code"] == "csv_scope_mismatch"


def test_wiki_preview_honors_exact_only_server_configuration(monkeypatch):
    resolve = Mock(return_value={"articles": [], "slots": [], "resolved_at": "2025-10-31T00:00:00Z"})
    monkeypatch.setattr("app.api.v1.research_workspace.resolve_wiki_choices", resolve)
    with client(workspace_wiki_exact_only=True) as local:
        current, owner = draft(local, {"source": "wiki_pageviews", "edition": "tr", "title": "Fictional article",
                                       "start": "2025-10-01", "end": "2025-10-31"})
        response = local.post(f"{ROOT}/drafts/{current['id']}/wiki-preview", headers=owner,
                              json={"version": current["version"]})
        assert response.status_code == 200
        assert resolve.call_count == 1 and resolve.call_args.kwargs == {"search_missing": False}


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


def test_insights_bind_to_a_run_and_reload_without_repeating_inference(monkeypatch):
    model = Mock(return_value={"priority": "context", "alternative": "recurrence"})
    monkeypatch.setattr("app.core.research_insights.request_model", model)
    with client() as local:
        scope, sample = csv_input("career", "b")
        points = sample["series"][0]["points"]
        points[1].update(status="observed", value=65)
        points[2]["value"] = 35
        summary = sample["summaries"][0]
        summary.update(observed=3, suppressed=0, peak={"date": points[1]["date"], "value": 65, "periods": 1},
                       last={"date": points[2]["date"], "value": 35, "periods": 1}, change=15)
        current, owner = draft(local, scope)
        run = wait(local, start(local, current, owner, csv=sample).json(), owner)
        package = run["evidence"][0]["package_id"]
        path = f"{ROOT}/runs/{run['id']}/insights/{package}"
        report = local.get(path, headers=owner).json()
        assert report["priorities"] is None and report["claims"][0]["changes"] == [45, -30]
        assert local.get(path, headers=LOCAL).status_code == 404
        assert local.get(path.replace(package, "0" * 32), headers=owner).status_code == 409
        assert local.post(path + "/interpretation", headers=owner,
                          json={"package_id": "0" * 32, "language": "tr"}).status_code == 409
        model.assert_not_called()
        result = local.post(path + "/interpretation", headers=owner, json={"package_id": package, "language": "tr"})
        assert result.status_code == 200 and result.json()["priorities"] == ["context", "recurrence"]
        assert local.get(path, headers=owner).json()["priorities"] == result.json()["priorities"]
        assert local.post(path + "/interpretation", headers=owner,
                          json={"package_id": package, "language": "en"}).json()["language"] == "en"
        model.assert_called_once()
        assert local.delete(f"{ROOT}/runs/{run['id']}", headers=owner).status_code == 200
        assert local.get(path, headers=owner).status_code == 404
        assert local.app.state.research_workspace.sessions[owner[HEADER]].insight_priorities == {}


def test_robustness_caches_only_an_evidence_bound_plan_and_keeps_verified_analysis(monkeypatch):
    chosen = {"focus": "halves", "counterweight": "movement", "test": "exclude_peak"}
    model = Mock(side_effect=[{**chosen, "cause": "fictional unsafe explanation"}, chosen])
    monkeypatch.setattr("app.core.research_robustness.request_model", model)
    with client() as local:
        scope, sample = csv_input("career", "b")
        points = [{"date": (date(2026, 9, 1) + timedelta(days=i)).isoformat(), "value": value, "status": "observed"}
                  for i, value in enumerate([20] * 30 + [100, 20, 20])]
        sample["series"][0]["points"] = points
        summary = sample["summaries"][0]
        first = {"date": points[0]["date"], "value": 20, "periods": 32}
        last = {**first, "date": points[-1]["date"]}
        peak = {"date": points[30]["date"], "value": 100, "periods": 1}
        summary.update(observations=33, observed=33, suppressed=0, first=first, last=last, peak=peak,
                       trough=first, last_period=last["date"], change=0)
        current, owner = draft(local, scope)
        run = wait(local, start(local, current, owner, csv=sample).json(), owner)
        package = run["evidence"][0]["package_id"]
        path = f"{ROOT}/runs/{run['id']}/insights/{package}/robustness"
        assert local.get(path, headers=LOCAL).status_code == 404
        assert local.get(path, headers=owner).json()["status"] == "sensitive"
        assert local.post(path + "/interpretation", headers=owner,
                          json={"package_id": "0" * 32, "language": "en"}).status_code == 409
        model.assert_not_called()
        for status in [422, 200, 200]:
            result = local.post(path + "/interpretation", headers=owner, json={"package_id": package, "language": "tr"})
            assert result.status_code == status
        assert result.json()["plan"] == chosen and model.call_count == 2
        assert local.get(path, headers=owner).json()["plan"] == chosen
        assert local.delete(f"{ROOT}/runs/{run['id']}", headers=owner).status_code == 200
        assert local.get(path, headers=owner).status_code == 404
        assert local.app.state.research_workspace.sessions[owner[HEADER]].robustness_plans == {}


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


@pytest.mark.parametrize("http,code", [(401, "provider_auth_required"), (403, "provider_denied"),
                                      (429, "rate_limited"), (None, "provider_unavailable")])
def test_google_failure_is_distinct_from_the_local_scope_gate(http, code):
    reason = "request_http_error" if http else "request_network_or_transport_failed"
    graph = Mock(return_value=(None, {"http_status": http, "reason": reason}))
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
