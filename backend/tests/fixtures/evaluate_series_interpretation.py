"""Compare the installed local model with a deterministic focus on 12 scenarios."""

from datetime import date, timedelta
import json
import sys

from app.core.local_interpretation import InterpretationError
from app.core.series_analysis import analyze_series
from app.core.series_interpretation import FOLLOW_UP, analysis_candidates, choose_interpretation


def points(values):
    return [{"date": (date(2025, 1, 1) + timedelta(days=i)).isoformat(), "value": value,
             "status": "observed" if value is not None else "missing"} for i, value in enumerate(values)]


SCENARIOS = [
    ("isolated_spike", [[20] * 14 + [160] + [20] * 13], "pageviews", "unusual"),
    ("flat", [[80] * 28], "pageviews", "flat"),
    ("window_missing", [[20] * 25 + [None, 20, 80]], "pageviews", "coverage"),
    ("zero_baseline", [[0] * 7 + [3] * 7 + [20] * 7], "pageviews", "zero_baseline"),
    ("three_complete_rising_weeks", [list(range(20, 41))], "pageviews", "sustained"),
    ("two_short_no_large_step", [[10, 12]], "pageviews", "descriptive"),
    ("aligned_difference", [[20] * 14, [35] * 14], "pageviews", "difference"),
    ("misleading_disjoint_coverage", [[100] * 7 + [None] * 7, [None] * 7 + [30] * 7], "pageviews", "coverage"),
    ("isolated_drop", [[80] * 14 + [10] + [80] * 13], "pageviews", "unusual"),
    ("weekly_means_turn", [[60] * 7 + [45] * 7 + [70] * 7], "pageviews", "windows"),
    ("gradual_two_window_change", [list(range(31, 45))], "explore_index_points", "windows"),
    ("ambiguous_explore_zero", [[20] * 6 + [0] + [30] * 7], "explore_index_points", "coverage"),
]


def main(port):
    rows = []
    for name, lines, unit, expected in SCENARIOS:
        report = analyze_series([points(line) for line in lines], unit, "daily")
        baseline = analysis_candidates(report)[0]
        row = {"scenario": name, "expected": expected, "baseline": baseline, "baseline_hit": baseline == expected}
        try:
            result = choose_interpretation(report, port)
            row |= {"model": result["focus"], "model_hit": result == {"focus": expected, "follow_up": FOLLOW_UP[expected]}, "validated": True}
        except InterpretationError as error:
            row |= {"failure": error.code, "model_hit": False, "validated": False}
        rows.append(row)
        print(json.dumps(row), flush=True)
    score = {field: sum(row[field] for row in rows) for field in ("baseline_hit", "model_hit", "validated")}
    print(json.dumps({"scenarios": len(rows), **score, "accepted":
                      score["validated"] == len(rows) and score["model_hit"] > score["baseline_hit"]}), flush=True)


if __name__ == "__main__":
    main(int(sys.argv[1]))
