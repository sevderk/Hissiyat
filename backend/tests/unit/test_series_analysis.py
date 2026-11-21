from datetime import date, timedelta
from unittest.mock import Mock

import pytest

from app.core.local_interpretation import InterpretationError
from app.core.series_analysis import analyze_series
from app.core.series_interpretation import choose_interpretation


def points(values, step=1):
    return [{"date": (date(2025, 1, 1) + timedelta(days=step * i)).isoformat(),
             "status": "observed" if value is not None else "missing", "value": value}
            for i, value in enumerate(values)]


def test_exact_windows_and_sustained_means_use_disjoint_daily_dates():
    report = analyze_series([points([10] * 7 + [20] * 7 + [30] * 7)], "pageviews", "daily")
    series = report["series"][0]
    assert (series["total"], series["mean"], series["median"]) == (420, 20, 20)
    assert series["windows"]["difference"] == 20
    assert series["windows"]["relative_percent"] == 200
    assert series["sustained"]["direction"] == "rising"
    assert series["peak"] == {"date": "2025-01-15", "value": 30}
    assert series["unusual_count"] == 2


def test_zero_baseline_and_source_specific_index_never_report_inapplicable_percent():
    wiki = analyze_series([points([0] * 7 + [20] * 7)], "pageviews", "daily")["series"][0]
    assert wiki["used"] == 14 and wiki["windows"]["relative_percent"] is None
    index = analyze_series([points([20] * 7 + [30] * 7)], "explore_index_points", "daily")["series"][0]
    assert index["windows"]["difference"] == 10 and index["windows"]["relative_percent"] is None
    assert index["total"] is None
    ambiguous = analyze_series([points([0] * 7 + [20] * 7)], "explore_index_points", "daily")["series"][0]
    assert ambiguous["used"] == 7 and ambiguous["windows"] is None


def test_pairs_exclude_missing_days_and_never_bridge_them_for_anomalies():
    left, right = points([20, None, 100, 100]), points([10, 60, 30, None])
    report = analyze_series([left, right], "pageviews", "daily")
    assert report["aligned"] == {"days": 2, "mean_difference": 40, "total_difference": 80}
    assert report["series"][0]["unusual_count"] == 0
    weekly = analyze_series([points([1] * 14, step=7)], "explore_index_points", "weekly")["series"][0]
    assert weekly["window_unavailable"] == "cadence" and weekly["sustained"] is None


@pytest.mark.parametrize("payload", [
    {"focus": "invented_event", "follow_up": "check_adjacent_days"},
    {"focus": "unusual", "follow_up": "repeat_aligned"},
    {"focus": "unusual", "follow_up": "check_adjacent_days", "number": 300},
    {"focus": "sustained", "follow_up": "check_adjacent_weeks"},
])
def test_invalid_or_uncorroborated_model_decisions_are_rejected(monkeypatch, payload):
    model = Mock(return_value=payload)
    monkeypatch.setattr("app.core.series_interpretation.request_model", model)
    report = analyze_series([points([20] * 7 + [300] + [20] * 7)], "pageviews", "daily")
    with pytest.raises(InterpretationError, match="unsupported_claim"):
        choose_interpretation(report, 8091)
    model.assert_called_once()


def test_valid_model_decision_preserves_exact_evidence_bound_ids(monkeypatch):
    selection = {"focus": "unusual", "follow_up": "check_adjacent_days"}
    model = Mock(return_value=selection)
    monkeypatch.setattr("app.core.series_interpretation.request_model", model)
    report = analyze_series([points([20] * 7 + [300] + [20] * 7)], "pageviews", "daily")
    assert choose_interpretation(report, 8091) == selection
    assert "source_reference" in model.call_args.args[0][1]["content"]
