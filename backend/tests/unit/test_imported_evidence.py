"""Fictional CSV aggregates and the already committed historical report; no retrieval."""
from copy import deepcopy
import json
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.imported_evidence import CsvSummary, csv_evidence, historical_evidence, polis_case_evidence
from app.core import local_interpretation as ai
from app.main import create_app


def summary():
    def point(day, value):
        return {"date": f"2026-09-{day:02}", "value": value, "periods": 1}
    return {"source": "csv", "url": "https://trends.google.com/trends/explore?date=2026-09-01%202026-10-31&geo=TR&q=fictional%20library",
        "region": "TR", "mode": "topic", "sha256": "a" * 64, "interval": "daily", "observations": 4,
        "observed": 2, "missing": 1, "suppressed": 1, "ambiguous_zero": 1,
        "first_period": "2026-09-01", "last_period": "2026-09-04",
        "peak": point(2, 10), "trough": point(1, 0), "first": point(1, 0), "last": point(2, 10), "change": 10}


def parse(value):
    return CsvSummary.model_validate_json(json.dumps(value))


def test_csv_origin_scale_geo_dates_and_aggregate_only_package():
    package = csv_evidence(parse(summary()))
    assert package.scope.source == "google_trends_csv" and package.scope.geography == "TR"
    assert package.scope.date_unit == "day" and package.scope.start_date == "2026-09-01"
    assert package.fictional is False  # User-supplied attribution, never independently verified origin.
    assert package.facts[0].values["missing"] == package.facts[0].values["suppressed"] == package.facts[0].values["ambiguous_zero"] == 1
    origin = next(f for f in package.facts if f.metric == "csv_origin")
    assert origin.values["attribution"] == "user_supplied" and origin.values["measurement"] == "request_relative_0_to_100"
    assert not any(key in package.model_dump_json() for key in ('csv_base64', '"points"', 'api_key'))
    assert [f.id for f in package.facts] == [f.id for f in csv_evidence(parse(summary())).facts]


@pytest.mark.parametrize("change", [
    lambda v: v.update(region="US"), lambda v: v.update(observed=3), lambda v: v.update(change=99),
    lambda v: v["peak"].update(value=101), lambda v: v["peak"].update(date="2025-01-01"),
    lambda v: v.update(last_period="2026-02-30"), lambda v: v.update(ambiguous_zero=0),
    lambda v: v.update(url=v["url"].replace('trends.google.com', 'example.invalid')),
    lambda v: v.update(url=v["url"] + '&q=forged'), lambda v: v.update(raw_text="FICTIONAL_PRIVATE"),
])
def test_invalid_client_metadata_counts_and_structures_are_rejected(change):
    value = deepcopy(summary()); change(value)
    with pytest.raises((ValueError, ValidationError)):
        parse(value)


def test_no_observed_values_abstains_and_does_not_fabricate_extremes():
    value = summary()
    value.update(observed=0, missing=4, suppressed=0, ambiguous_zero=0, peak=None, trough=None, first=None, last=None, change=None)
    package = csv_evidence(parse(value))
    assert package.status == "insufficient"
    assert not any(f.metric in ('csv_extremes', 'csv_change') for f in package.facts)


@pytest.mark.parametrize("question,old,new,shared,hits", [("wages", 65, 100, 35, 2), ("job_opportunities", 42, 76, 42, 1)])
def test_pinned_historical_report_preserves_policy_denominators_and_weak_clusters(question, old, new, shared, hits):
    package = historical_evidence(question)
    assert package.scope.start_date == '2015-01-01' and package.scope.end_date == '2017-12-31'
    assert package.scope.geography == 'UNKNOWN' and package.scope.analyzed_documents == new
    coverage = next(f for f in package.facts if f.metric == 'historical_coverage')
    assert coverage.values['legacy'] == old and coverage.values['updated'] == new and coverage.values['shared'] == shared
    expressions = next(f for f in package.facts if f.metric == 'historical_expressions')
    assert expressions.values['updated'] == hits and expressions.values['paired_updated'] == 0
    assert any(f.metric == 'topic_validity' and f.kind == 'insufficient' for f in package.facts)
    serialized = package.model_dump_json()
    assert 'author_id' not in serialized and '"text"' not in serialized


@pytest.mark.parametrize("replacement", ["10 searches", "10%", "10 index points on September 1, 2026"])
def test_csv_v2_rejects_wrong_unit_or_date(monkeypatch, replacement):
    package = csv_evidence(parse(summary()))

    def select(_messages, schema, _port):
        chosen = {key: field["enum"][0] for key, field in schema["properties"].items()}
        chosen["extremes"] = f"The highest observed value was {replacement}."
        return chosen

    monkeypatch.setattr(ai, "request_model", select)
    with pytest.raises(ai.InterpretationError, match="^unsupported_claim$"):
        ai.generate_interpretation(package, "en", 8091)


@pytest.mark.parametrize("language", ["en", "tr"])
def test_eligible_csv_uses_v2_bound_to_imported_evidence(monkeypatch, language):
    package = csv_evidence(parse(summary()))
    model = MagicMock(side_effect=lambda _, schema, _port: {
        key: field["enum"][0] for key, field in schema["properties"].items()})
    monkeypatch.setattr(ai, "request_model", model)
    result = ai.generate_interpretation(package, language, 8091)
    assert result["prompt_version"] == ai.PROMPT_VERSION
    report = result["result"]
    assert report["language"] == language and report["scope"]["geography"] == "TR"
    assert [part["evidence_id"] for part in report["answer"]] == ["E03", "E02", "E01", "E05"]
    model.assert_called_once()


def test_published_polis_case_does_not_require_the_private_export():
    package = polis_case_evidence()
    coverage = next(fact for fact in package.facts if fact.metric == 'polis_coverage')
    vote = next(fact for fact in package.facts if fact.metric == 'polis_votes')
    assert package.scope.start_date == '2019-08-12'
    assert not package.fictional and package.scope.geography == 'UNKNOWN'
    assert coverage.values == {'examined': 316, 'eligible': 2, 'selected': 1, 'respondents': 315}
    assert vote.values == {'statement': 92, 'agree': 224, 'disagree': 54, 'pass': 37, 'responses': 315}
    assert vote.denominator == 315
    assert [fact.values['statement'] for fact in package.facts if fact.metric == 'polis_votes'] == [92]


def test_model_status_is_development_loopback_only_and_never_generates(monkeypatch):
    settings = Settings(_env_file=None, environment='development', local_research='1', local_interpretation='1',
        database_name=None, database_user=None, database_password=None)
    status = MagicMock(return_value='ready')
    monkeypatch.setattr('app.api.v1.local_interpretation.model_status', status)
    path = '/api/v1/local/interpretation/status'
    headers = {'X-Hissiyat-Local-Research': '1'}
    with TestClient(create_app(settings), base_url='http://127.0.0.1:8064', client=('127.0.0.1', 50000)) as client:
        assert client.get(path).status_code == 404
        assert client.head(path).status_code == 404
        response = client.head(path, headers=headers)
        assert response.status_code == 200 and response.content == b''
        assert response.headers['x-hissiyat-interpretation-version'] == ai.PROMPT_VERSION
        assert response.headers['cache-control'] == 'no-store'
        status.assert_not_called()
        assert client.get(path, headers=headers).json() == {'status': 'ready', 'prompt_version': ai.PROMPT_VERSION}
        assert client.post('/api/v1/local/evidence', json={'source': 'polis_case', 'agree': 999}, headers=headers).status_code == 400
        assert client.post('/api/v1/local/evidence', json={'source': 'polis_case'}, headers=headers).status_code == 200
    status.assert_called_once_with(settings.local_interpretation_port)
    with TestClient(create_app(settings.model_copy(update={'environment': 'production'}))) as client:
        assert client.get(path, headers=headers).status_code == 404
        assert client.head(path, headers=headers).status_code == 404


def test_local_evidence_route_reuses_existing_authorization_and_never_accepts_historical_numbers(monkeypatch):
    settings = Settings(_env_file=None, environment='development', local_research='1', local_interpretation='1',
        database_name=None, database_user=None, database_password=None)
    app = create_app(settings)
    model = MagicMock()
    monkeypatch.setattr('app.api.v1.local_interpretation.generate_interpretation', model)
    with TestClient(app, base_url='http://127.0.0.1:8064', client=('127.0.0.1', 50000)) as client:
        path='/api/v1/local/evidence'; headers={'X-Hissiyat-Local-Research':'1'}
        body={'source':'historical','question':'wages'}
        assert client.post(path,json=body).status_code == 404
        assert client.post(path,json=body,headers={**headers,'Origin':'https://example.invalid'}).status_code == 404
        assert client.post(path,json={**body,'counts':999},headers=headers).status_code == 400
        response=client.post(path,json=body,headers=headers)
        assert response.status_code == 200 and response.headers['cache-control']=='no-store'
        assert app.state.interpretation_evidence.package_id==response.json()['package_id']
        assert client.post(path,json=summary(),headers=headers).status_code == 200
        model.assert_not_called()
    with TestClient(create_app(settings.model_copy(update={'environment':'production'}))) as client:
        assert client.post('/api/v1/local/evidence',json=body).status_code==404


@pytest.mark.parametrize("language", ["tr", "en"])
def test_prepared_historical_evidence_remains_readable_without_v1(monkeypatch, language):
    settings = Settings(_env_file=None, environment="development", local_research="1", local_interpretation="1",
                        database_name=None, database_user=None, database_password=None)
    model = MagicMock()
    monkeypatch.setattr(ai, "request_model", model)
    headers = {"X-Hissiyat-Local-Research": "1"}
    with TestClient(create_app(settings), base_url="http://127.0.0.1:8064", client=("127.0.0.1", 50000)) as client:
        prepared = client.post("/api/v1/local/evidence", json={"source": "historical", "question": "wages"}, headers=headers)
        assert prepared.status_code == 200
        package = prepared.json()
        assert package["scope"]["source"] == "civil_comments" and package["scope"]["geography"] == "UNKNOWN"
        response = client.post("/api/v1/local/interpretation", headers=headers,
                               json={"package_id": package["package_id"], "language": language})
        assert response.status_code == 422 and response.json() == {"code": "interpretation_not_supported"}
    model.assert_not_called()
