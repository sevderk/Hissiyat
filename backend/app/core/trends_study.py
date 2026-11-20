"""Explicit simulation of a reviewed Trends research intent, without provider I/O."""

from calendar import monthrange
from datetime import UTC, date, datetime, timedelta
from math import isfinite
import sys
from typing import Literal

from pydantic import Field, model_validator

from app.core.trends_capabilities import PlannedScope

SIMULATION_VERSION = "trends_study_fixture_v1"
GRAPH_MODES = {"series", "historical_daily_interest"}
RISING_MODES = {"rising_queries", "rising_topics"}
TOPIC_MODES = {"top_topics", "rising_topics"}


class TrendsSimulationScope(PlannedScope):
    source: Literal["trends_simulation"]
    day: str | None = Field(default=None, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")

    @model_validator(mode="after")
    def check_scope(self):
        today = datetime.now(UTC).date()
        if self.mode == "historical_trending_searches":
            if (not self.day or self.terms or not self.geography or self.start_month or self.end_month
                    or self.property or self.category or not date(2000, 1, 1) <= date.fromisoformat(self.day) <= today):
                raise ValueError("invalid_daily_ranking_scope")
        else:
            if self.day or (self.mode in GRAPH_MODES and (not self.start_month or not self.end_month or not self.geography)):
                raise ValueError("invalid_study_scope")
            self.review(today)
        return self


def documented_growth(raw):
    """Guide p. 6 defines the sentinel, independently of the response field mapping."""
    if type(raw) not in (int, float) or not 0 <= raw <= sys.float_info.max or not isfinite(raw):
        raise ValueError("invalid_growth_value")
    return {"status": "breakout", "value": None} if raw == sys.float_info.max else {"status": "value", "value": raw}


def _study_periods(scope):
    start = date.fromisoformat(scope.start_month + "-01")
    end = date.fromisoformat(scope.end_month + "-01")
    if scope.mode == "historical_daily_interest":
        last = end.replace(day=monthrange(end.year, end.month)[1])
        return "daily", [start + timedelta(days=i) for i in range((last - start).days + 1)]
    distance = (end.year - start.year) * 12 + end.month - start.month
    return "monthly", [date(start.year + (start.month - 1 + i) // 12, (start.month - 1 + i) % 12 + 1, 1)
                       for i in range(distance + 1)]


def simulate_trends_study(scope):
    """Construct a separated fixture result from the same reviewed request shape."""
    mode = scope.mode
    if mode == "historical_trending_searches":
        return {"source": "fictional_trends_study", "version": SIMULATION_VERSION, "method": None,
                "measurement": "fictional_rank", "rows": [{"key": f"sample-{i}", "value": rank, "status": "value"}
                for i, rank in enumerate((1, 2, 3), start=1)]}
    method, _ = scope.sdk_request(datetime.now(UTC).date())
    result = {"source": "fictional_trends_study", "version": SIMULATION_VERSION, "method": method}
    if mode in GRAPH_MODES:
        cadence, periods = _study_periods(scope)
        cycle = (29, 41, 37, 53, 47, 57, 72, 69, 64, 76, 74, 81, 63)
        return {**result, "measurement": "fictional_index", "cadence": cadence, "points": [
            {"date": day.isoformat(), "value": None if i % 13 == 12 else cycle[i % len(cycle)],
             "status": "missing" if i % 13 == 12 else "observed"} for i, day in enumerate(periods)]}
    if mode == "comparison":
        keys, values = scope.terms, (62, 45)
    elif mode == "geography":
        keys, values = ("area-1", "area-2", "area-3"), (65, 48, 26)
    else:
        prefix = "topic" if mode in TOPIC_MODES else "query"
        keys = [f"{prefix}-{i}" for i in range(1, 4)]
        values = (sys.float_info.max, 75, 30) if mode in RISING_MODES else (1, 2, 3)
    measurement = "fictional_growth" if mode in RISING_MODES else (
        "fictional_index" if mode in {"comparison", "geography"} else "fictional_rank")
    return {**result, "measurement": measurement, "rows": [
        {"key": key, **(documented_growth(value) if mode in RISING_MODES else {"value": value, "status": "value"})}
        for key, value in zip(keys, values)]}
