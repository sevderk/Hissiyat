from copy import deepcopy
from datetime import date, timedelta
from unittest.mock import Mock

import pytest

from app.core.local_interpretation import InterpretationError
from app.core.research_evidence import EvidencePackage
from app.core.research_insights import analyze_export, prioritize_insights, validate_priorities
from app.core.trends_capabilities import CAPABILITIES, PlannedScope


def fixture_run(values, *, skip=None):
    url = "https://trends.google.com/trends/explore?geo=TR&q=fictional%20research&date=2025-01-01%202025-02-01"
    scope = {"regions": ["TR"], "term": "fictional research", "start": "2025-01-01", "end": "2025-02-01",
             "sha256": "a" * 64, "url": url}
    points = [{"date": (date(2025, 1, 1) + timedelta(days=index + (skip is not None and index >= skip))).isoformat(),
               "status": "missing" if value is None else "observed", "value": value} for index, value in enumerate(values)]
    run = {"id": "b" * 32, "source": "explore", "scope": scope, "result": {"kind": "explore", "data": {
        "interval": "daily", "series": [{"region": "TR", "points": points}]}}}
    package = EvidencePackage.model_validate({"package_id": "c" * 32, "created_at": "2025-03-01T00:00:00+00:00",
        "scope": {"source": "google_trends_csv", "family": "search_interest", "mode": "topic", "query": scope["term"],
                  "start_date": scope["start"], "end_date": scope["end"], "date_unit": "day", "geography": "TR",
                  "requested_geography": "TR", "language_filter": None, "content": None, "analyzed_documents": 0},
        "fictional": False, "status": "exploratory", "source_reference": url,
        "facts": [{"id": "E01", "metric": "csv_origin", "unit": "metadata", "kind": "observed", "denominator": None,
                   "values": {"sha256": scope["sha256"], "measurement": "request_relative_0_to_100"}, "method": "local_server_csv_parser"}]})
    return run, package


def test_new_features_are_recomputed_with_role_specific_windows_and_denominators():
    result = analyze_export(*fixture_run([20, 25, 30, 65, 40, 45, 55, 60, 70]))
    comparison, reversal = result["claims"]
    assert comparison["changes"] == pytest.approx([110 / 3])
    assert [p["n"] for p in comparison["periods"]] == [3, 3]
    assert [p["first"] for p in comparison["periods"]] == ["2025-01-01", "2025-01-07"]
    assert reversal["changes"] == [35, -25]
    assert [p["first"] for p in reversal["periods"]] == ["2025-01-03", "2025-01-04", "2025-01-05"]
    assert all(item["uncertainty"] == "unverified" for item in result["candidates"])


@pytest.mark.parametrize("values,skip", [([20, 0, 60, None, 20, 50], None), ([20, 65, 25], 1),
                                         ([10, 11, 12, 13, 14, 15], None), ([40, 80, 70, 90], 2)])
def test_insufficient_or_discontinuous_series_abstains(values, skip):
    result = analyze_export(*fixture_run(values, skip=skip))
    assert result["claims"] == [] and result["candidates"] == []
    assert sum(result["coverage"][key] for key in ("usable", "zero", "missing", "suppressed")) == len(values)


def test_export_scope_and_hash_are_required_and_never_cross_source():
    run, package = fixture_run([20, 65, 25])
    for alteration in ("term", "sha256", "url", "start", "regions"):
        changed = deepcopy(run)
        changed["scope"][alteration] = ["US"] if alteration == "regions" else "mismatch"
        with pytest.raises(InterpretationError, match="evidence_expired"):
            analyze_export(changed, package)
    run["source"] = "trends"
    with pytest.raises(InterpretationError, match="interpretation_not_supported"):
        analyze_export(run, package)


@pytest.mark.parametrize("answer", [
    {"priority": "The market caused it", "alternative": "context"},
    {"priority": "context", "alternative": "recurrence", "count": 40},
    {"priority": "context", "alternative": "recurrence", "date": "2025-01-12"},
    {"priority": "context", "alternative": "context"},
    {"priority": "persist", "alternative": "recurrence"},
    {"priority": "context", "alternative": ["recurrence"]},
])
def test_model_cannot_invent_causal_text_numeric_claims_dates_or_foreign_options(answer):
    result = analyze_export(*fixture_run([20, 65, 25]))
    with pytest.raises(InterpretationError, match="unsupported_claim"):
        validate_priorities(answer, result["candidates"])


def test_only_projected_features_reach_qwen_and_insufficient_evidence_never_calls_it(monkeypatch):
    model = Mock(return_value={"priority": "context", "alternative": "recurrence"})
    monkeypatch.setattr("app.core.research_insights.request_model", model)
    report = analyze_export(*fixture_run([20, 65, 25]))
    output = prioritize_insights(report, "tr", 8091)
    assert output["priorities"] == ["context", "recurrence"] and output["package_id"] == report["package_id"]
    messages = str(model.call_args.args[0])
    assert not any(secret in messages for secret in ("fictional research", "2025-01", "trends.google.com", "aaaaaaaa", ": 65"))
    with pytest.raises(InterpretationError, match="no_matching_evidence"):
        prioritize_insights(analyze_export(*fixture_run([20, 0, 25])), "en", 8091)
    model.assert_called_once()


def test_provider_design_definitions_have_no_ready_mode_or_unverified_outputs():
    assert {item.method for item in CAPABILITIES.values()} == {"getGraph", "getGraphAverages", "regions().list",
        "getTopQueries", "getRisingQueries", "getTopTopics", "getRisingTopics", None}
    assert all(not item.allow_live and not item.response_schema_verified and not item.display_verified for item in CAPABILITIES.values())
    assert all(item.retention == "no_provider_payload_retention" for item in CAPABILITIES.values())
    today = date(2026, 11, 20)
    assert PlannedScope(mode="comparison", terms=["apple", "orange"]).review(today).state == "pending"
    assert PlannedScope(mode="rising_topics", terms=["apple"]).review(today).filters == ("term",)
    assert PlannedScope(mode="historical_daily_interest", terms=["career"], start_month="2026-09", end_month="2026-10",
                        geography="TR").review(today).measurement_required == "verified_daily_cadence_for_known_term"
    with pytest.raises(ValueError, match="trends_mode_unavailable"):
        PlannedScope(mode="historical_trending_searches").review(today)
    with pytest.raises(ValueError, match="filters_unverified_for_method"):
        PlannedScope(mode="top_queries", terms=["apple"], geography="TR").review(today)
    with pytest.raises(ValueError, match="invalid_month_range"):
        PlannedScope(mode="series", terms=["apple"], start_month="2025-09", end_month="2026-10").review(today)
