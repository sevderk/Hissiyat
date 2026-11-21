from datetime import date, timedelta

import pytest

from app.core.cross_study import compare_sources, cross_csv
from app.core.research import ResearchError
from app.core.research_workspace import CrossScope


def line(values):
    return [{"date": (date(2025, 10, 1) + timedelta(days=index)).isoformat(), "value": value,
             "status": "missing" if value is None else "observed"} for index, value in enumerate(values)]


def test_compare_uses_independent_units_and_matching_daily_windows():
    result = compare_sources({"points": line([10] * 7 + [20] * 7 + [30] * 7)},
                             line([35] * 7 + [30] * 7 + [20] * 7))
    assert result["paired_days"] == 21
    assert result["direction"] == "different"
    assert result["directions"] == ["rising", "falling"]
    left, right = result["summaries"]
    assert (left["windows"]["difference"], left["windows"]["relative_percent"]) == (20, 200)
    assert (right["windows"]["difference"], right["windows"]["relative_percent"]) == (-15, None)
    assert left["sustained"]["direction"] == "rising"
    assert right["sustained"]["direction"] == "falling"


def test_missing_suppressed_and_explore_zero_cannot_become_a_paired_week():
    wiki = line([0] * 7 + [100] * 7)
    explore = line([10, 0, None, 15, 20, 10, 25] + [30] * 7)
    explore[2]["status"] = "suppressed"
    del explore[0]
    result = compare_sources({"points": wiki}, explore)
    assert result["explore"][0] == {"date": "2025-10-01", "value": None, "status": "missing"}
    assert result["explore_ambiguous_zero"] == 1
    assert result["paired_days"] == 11
    assert result["direction"] is None
    assert result["summaries"][0]["windows"]["relative_percent"] is None


def test_fractional_rounding_does_not_turn_equal_windows_into_a_direction():
    values = [0.1, 0.2, 0.3, 0.4, 0.6, 0.8, 0.9]
    result = compare_sources({"points": line([0] * 14)}, line(values + values[::-1]))
    assert result["directions"] == ["flat", "flat"]
    assert result["summaries"][1]["windows"]["difference"] == 0


def test_supported_scope_rejects_mismatch_and_non_daily_input():
    scope = CrossScope.model_validate({
        "source": "wiki_explore", "question": "Fictional comparison question",
        "wiki": {"source": "wiki_pageviews", "title": "Fictional example", "edition": "en",
                 "start": "2025-10-01", "end": "2025-10-21"},
        "explore": {"source": "explore",
                    "url": "https://trends.google.com/trends/explore?date=2025-10-02%202025-10-31&geo=TR&q=fiction",
                    "term": "fiction", "regions": ["TR"], "sha256": "a" * 64,
                    "start": "2025-10-02", "end": "2025-10-31"},
    })
    assert not scope.compatible()

    class Export:
        def result_for(self, explore):
            assert explore == scope.explore
            return {"data": {"interval": "weekly"}}, []

    with pytest.raises(ResearchError) as error:
        cross_csv(scope, Export())
    assert error.value.code == "cross_daily_required"
