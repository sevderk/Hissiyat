from datetime import date, timedelta
from unittest.mock import Mock

import pytest

from app.core.local_interpretation import InterpretationError
from app.core.research_robustness import analyze_robustness, synthesize, validate_synthesis
from tests.fixtures.evaluate_insights import study


def analyze(values):
    return analyze_robustness(*study(values))


def test_constant_and_sustained_changes_agree_on_all_settings():
    assert analyze([40] * 40)["status"] == "below_threshold"
    for early, late, status in ((20, 60, "consistent_up"), (60, 20, "consistent_down")):
        report = analyze([early] * 20 + [late] * 20)
        assert report["status"] == status
        assert len(report["windows"]) == 6
        assert set(item["delta"] for item in report["windows"]) == {late - early}
        assert report["halves"] == {"slots": 20, "used": [20, 20], "middle_omitted": False,
                                    "mean_delta": late - early, "median_delta": late - early,
                                    "without_max_delta": late - early}
        assert report["movement"] == {"pairs": 39, "large_steps": 1, "median_step": 0,
                                       "triples": 38, "reversals": 0, "peaks": 0}


def test_single_spike_drives_an_edge_but_not_full_period():
    report = analyze([20] * 30 + [100, 20, 20])
    assert report["status"] == "sensitive"
    assert report["windows"][0] == {"width": 3, "offset": 0, "delta": 80 / 3}
    assert report["windows"][-1]["delta"] == 80 / 14
    assert report["halves"]["middle_omitted"]
    assert report["halves"]["mean_delta"] == 5
    assert report["halves"]["median_delta"] == report["halves"]["without_max_delta"] == 0
    assert report["movement"]["peaks"] == report["movement"]["reversals"] == 1


def test_missing_suppressed_zero_and_omitted_slots_break_sequences():
    run, package = study([20, 55, 0, 40, None, 80, 10, 50] + [20] * 24)
    points = run["result"]["data"]["series"][0]["points"]
    points[4]["status"] = "suppressed"
    points[6]["status"] = "missing"
    points[6]["value"] = None
    del points[7]
    report = analyze_robustness(run, package)
    assert report["coverage"] == {"slots": 32, "usable": 28, "zero": 1, "missing": 1, "suppressed": 1, "absent": 1}
    assert report["movement"]["pairs"] == 24
    assert report["movement"]["reversals"] == 0
    assert report["status"] == "insufficient"


def test_threshold_comparisons_use_decimal_values_without_binary_rounding():
    report = analyze([20.1] * 14 + [30.1, 20.1] + [30.1] * 14)
    assert report["windows"][0]["delta"] == 10
    assert report["movement"]["large_steps"] == 3
    assert report["movement"]["reversals"] == 2
    assert report["movement"]["peaks"] == 1


def test_weekly_grid_and_unsupported_monthly_cadence():
    run, package = study([35] * 35)
    data = run["result"]["data"]
    data["interval"] = "weekly"
    for i, point in enumerate(data["series"][0]["points"]):
        point["date"] = (date(2025, 1, 1) + timedelta(days=i * 7)).isoformat()
    assert analyze_robustness(run, package)["status"] == "below_threshold"
    data["interval"] = "monthly"
    report = analyze_robustness(run, package)
    assert report["status"] == "insufficient" and report["movement"] is None
    assert report["allowed"] == []


@pytest.mark.parametrize("payload", [
    {"focus": "halves", "counterweight": "windows", "test": "compare_blocks"},
    {"focus": "windows", "counterweight": "halves", "test": "compare_blocks", "count": 900},
    {"focus": "coverage", "counterweight": "windows", "test": "recover_coverage"},
    {"focus": "windows", "counterweight": "halves", "test": "An election caused the reversal"},
    {"focus": "windows", "counterweight": "halves", "test": []},
])
def test_validator_rejects_incompatible_and_invented_claims(payload):
    with pytest.raises(InterpretationError, match="unsupported_claim"):
        validate_synthesis(payload, ["compare_blocks"])


def test_local_synthesis_omits_private_scope_and_abstains_when_sparse(monkeypatch):
    selected = {"focus": "halves", "counterweight": "movement", "test": "exclude_peak"}
    model = Mock(return_value=selected)
    monkeypatch.setattr("app.core.research_robustness.request_model", model)
    sparse = analyze([10, None, 20, 0, 40])
    with pytest.raises(InterpretationError, match="no_matching_evidence"):
        synthesize(sparse, 18093)
    model.assert_not_called()
    report = analyze([20] * 30 + [100, 20, 20])
    assert synthesize(report, 18093, choice_order=list(reversed(report["allowed"]))) == selected
    messages, schema, port = model.call_args.args
    assert port == 18093
    assert all(private not in str(messages) for private in (report["first"], report["run_id"], "fictional research", "https://", '"TR"'))
    for branch in schema["anyOf"]:
        constrained = {key: field["enum"][0] for key, field in branch["properties"].items()}
        assert validate_synthesis(constrained, report["allowed"]) == constrained
