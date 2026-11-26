"""Bounded parsing, cadence inference, and summarization of Google Trends Research API graphs."""

from collections import Counter
from datetime import date, timedelta
import math
import re
from typing import Literal
import unicodedata

from pydantic import BaseModel, ConfigDict, Field

TERM = "career"
MAX_POINTS = 2000
MAX_TERMS = 5
CADENCES = ("daily", "weekly", "monthly", "yearly")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
MONTH_DATE = re.compile(r"[0-9]{4}-[0-9]{2}")
YEAR_DATE = re.compile(r"[0-9]{4}")
GEO = re.compile(r"(?:worldwide|[A-Z]{2}(?:-[A-Z0-9]{1,3})?)")


def _fold_term(value: str) -> str:
    """Locale-resilient term normalization (handles Turkish İ/I/ı and combining diacritics)."""
    cleaned = " ".join(unicodedata.normalize("NFC", value).split())
    cleaned = cleaned.replace("İ", "i").replace("I", "i").replace("ı", "i")
    decomposed = unicodedata.normalize("NFKD", cleaned.casefold())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


class GraphError(ValueError):
    """Messages are fixed and contain no response material."""


class DocumentedFields(BaseModel):
    """Field mapping from the owner's authenticated docs, never guessed from data."""

    model_config = ConfigDict(extra="forbid", strict=True)

    geography: str = Field(min_length=1, max_length=64)
    cadence: str = Field(min_length=1, max_length=64)
    date: str = Field(min_length=1, max_length=64)
    value: str = Field(min_length=1, max_length=64)
    status: str = Field(min_length=1, max_length=64)
    statuses: dict[str, Literal["observed", "missing", "suppressed"]] = Field(min_length=1, max_length=3)


class SummaryContract(DocumentedFields):
    """Operator-confirmed provider documentation and permission for local summaries."""

    measurement: Literal["consistently_scaled_search_interest"]
    display: Literal["local_summary"]


def graph_line(payload, term=TERM):
    if not isinstance(payload, dict) or not isinstance(payload.get("lines"), list) or len(payload["lines"]) != 1:
        raise GraphError("unexpected_lines")
    line = payload["lines"][0]
    if not isinstance(line, dict) or line.get("term") != term:
        raise GraphError("unexpected_term")
    points = line.get("points")
    if not isinstance(points, list) or not 0 < len(points) <= MAX_POINTS or not all(isinstance(p, dict) for p in points):
        raise GraphError("unexpected_points")
    return line


def _period_date(value, *, flexible: bool = False):
    if not isinstance(value, str):
        raise GraphError("invalid_period_start")
    raw = value.strip()
    if DATE.fullmatch(raw):
        iso = raw
    elif flexible and len(raw) >= 10 and DATE.fullmatch(raw[:10]) and raw[10] in ("T", " "):
        iso = raw[:10]
    elif flexible and MONTH_DATE.fullmatch(raw):
        iso = raw + "-01"
    elif flexible and YEAR_DATE.fullmatch(raw):
        iso = raw + "-01-01"
    else:
        raise GraphError("invalid_period_start")
    try:
        return date.fromisoformat(iso)
    except ValueError:
        raise GraphError("invalid_period_start") from None


def _next(previous, current, cadence):
    if cadence == "daily" or cadence == "weekly":
        return (current - previous) == timedelta(days=1 if cadence == "daily" else 7)
    if cadence == "monthly":
        return current.year * 12 + current.month == previous.year * 12 + previous.month + 1
    return current.year == previous.year + 1


def infer_cadence(dates: list[date]) -> Literal["daily", "weekly", "monthly", "yearly"]:
    """Deterministically infer cadence from strictly increasing ISO dates."""
    if len(dates) < 2:
        return "monthly" if len(dates) == 1 and dates[0].day == 1 else "daily"
    gaps = [(right - left).days for left, right in zip(dates, dates[1:])]
    if any(gap <= 0 for gap in gaps):
        raise GraphError("invalid_period_sequence")
    common_gap = Counter(gaps).most_common(1)[0][0]
    if common_gap == 1:
        return "daily"
    if common_gap == 7:
        return "weekly"
    if 28 <= common_gap <= 31:
        return "monthly"
    if 365 <= common_gap <= 366:
        return "yearly"
    if all(28 <= gap <= 31 for gap in gaps):
        return "monthly"
    if all(365 <= gap <= 366 for gap in gaps):
        return "yearly"
    if min(gaps) == 1:
        return "daily"
    if min(gaps) == 7:
        return "weekly"
    return "daily"


def _numeric_value(raw):
    if raw is None:
        return None
    if type(raw) not in (int, float) or (type(raw) is int and abs(raw) > (2 ** 53 - 1)) or not math.isfinite(raw):
        raise GraphError("invalid_observed_value")
    if raw < 0:
        raise GraphError("invalid_observed_value")
    return raw


def _parse_v1beta_line(line: dict, expected_term: str, *, geography: str, start_month: str, end_month: str) -> dict:
    raw_term = line.get("term")
    if not isinstance(raw_term, str) or not raw_term.strip():
        raise GraphError("unexpected_term")
    if _fold_term(raw_term) != _fold_term(expected_term):
        raise GraphError("unexpected_term")
    raw_points = line.get("points")
    if (not isinstance(raw_points, list) or not 0 < len(raw_points) <= MAX_POINTS
            or not all(isinstance(p, dict) for p in raw_points)):
        raise GraphError("unexpected_points")

    parsed: list[tuple[date, int | float | None]] = []
    previous = None
    for point in raw_points:
        day = _period_date(point.get("date"), flexible=True)
        if previous is not None and day <= previous:
            raise GraphError("invalid_period_sequence")
        value = _numeric_value(point.get("value"))
        parsed.append((day, value))
        previous = day

    dates = [day for day, _ in parsed]
    cadence = infer_cadence(dates)

    # Allow provider bucket anchors: weekly up to 7 days before start_month-01, yearly anchored to Jan 1.
    start_anchor = date.fromisoformat(start_month + "-01")
    if cadence == "yearly":
        earliest_allowed = date(start_anchor.year, 1, 1)
    elif cadence == "weekly":
        earliest_allowed = start_anchor - timedelta(days=7)
    else:
        earliest_allowed = start_anchor
    end_year, end_m = map(int, end_month.split("-"))
    next_month = date(end_year + (end_m == 12), (end_m % 12) + 1, 1)
    latest_allowed = next_month - timedelta(days=1)
    if dates[0] < earliest_allowed or dates[-1] > latest_allowed:
        raise GraphError("unverified_response_scope")

    if cadence == "daily" and len(parsed) >= 2:
        total_span = (dates[-1] - dates[0]).days + 1
        if total_span > MAX_POINTS:
            raise GraphError("unexpected_points")
        by_day = {day: value for day, value in parsed}
        points = []
        for offset in range(total_span):
            current = dates[0] + timedelta(days=offset)
            if current in by_day and by_day[current] is not None:
                points.append({"date": current.isoformat(), "value": by_day[current], "status": "observed"})
            else:
                points.append({"date": current.isoformat(), "value": None, "status": "missing"})
    else:
        points = [
            {"date": day.isoformat(), "value": value, "status": "observed" if value is not None else "missing"}
            for day, value in parsed
        ]

    summary = _summarize_points(points, geography=geography, cadence=cadence)
    return {"term": expected_term, "provider_term": raw_term, "cadence": cadence, "points": points, "summary": summary}


def _summarize_points(points: list[dict], *, geography: str, cadence: str) -> dict:
    first, last = points[0]["date"], points[-1]["date"]
    observed = [point for point in points if point["status"] == "observed" and point["value"] != 0]
    if any(point["value"] < 0 for point in observed):
        raise GraphError("invalid_observed_value")
    peak = max((point["value"] for point in observed), default=None)
    peak_periods = [point["date"] for point in observed if point["value"] == peak]
    direction = "insufficient"
    if len(observed) >= 2:
        start_val, end_val = observed[0]["value"], observed[-1]["value"]
        direction = "increased" if end_val > start_val else "decreased" if end_val < start_val else "unchanged"
    return {
        "geography": geography, "cadence": cadence,
        "first_period": first, "last_period": last, "nonzero": len(observed),
        "ambiguous_zero": sum(point["status"] == "observed" and point["value"] == 0 for point in points),
        "missing": sum(point["status"] == "missing" for point in points),
        "suppressed": sum(point["status"] == "suppressed" for point in points),
        "peak_period": peak_periods[0] if peak_periods else None, "peak_ties": len(peak_periods),
        "peak_value": peak,
        "first_value": observed[0]["value"] if observed else None,
        "last_value": observed[-1]["value"] if observed else None,
        "direction": direction,
    }


def parse_v1beta_graph(payload: object, *, terms: list[str], geography: str, start_month: str, end_month: str,
                       fictional: bool = False) -> dict:
    """Parse real Google Trends Research API v1beta getGraph wire payloads."""
    if not terms or len(terms) > MAX_TERMS:
        raise GraphError("unexpected_term")
    if not isinstance(geography, str) or not GEO.fullmatch(geography):
        raise GraphError("unknown_geography_or_cadence")
    if not isinstance(payload, dict) or not isinstance(payload.get("lines"), list):
        raise GraphError("unexpected_lines")
    raw_lines = payload["lines"]
    if len(raw_lines) != len(terms) or not all(isinstance(item, dict) for item in raw_lines):
        raise GraphError("unexpected_lines")

    by_term = {}
    for item in raw_lines:
        raw_term = item.get("term")
        if not isinstance(raw_term, str) or not raw_term.strip():
            raise GraphError("unexpected_term")
        key = _fold_term(raw_term)
        if key in by_term:
            raise GraphError("unexpected_lines")
        by_term[key] = item

    parsed_series = []
    for requested_term in terms:
        matched = by_term.get(_fold_term(requested_term))
        if matched is None:
            raise GraphError("unexpected_term")
        parsed_series.append(_parse_v1beta_line(
            matched, requested_term, geography=geography, start_month=start_month, end_month=end_month,
        ))

    cadence_rank = {name: rank for rank, name in enumerate(CADENCES)}
    cadence = min((item["cadence"] for item in parsed_series), key=lambda name: cadence_rank[name])

    # Align dates across multi-term lines so TrendPlot receives a shared calendar axis.
    if len(parsed_series) > 1:
        all_dates = sorted({point["date"] for item in parsed_series for point in item["points"]})
        if len(all_dates) > MAX_POINTS:
            raise GraphError("unexpected_points")
        for item in parsed_series:
            lookup = {point["date"]: point for point in item["points"]}
            item["points"] = [lookup.get(day, {"date": day, "value": None, "status": "missing"}) for day in all_dates]
            item["summary"] = _summarize_points(item["points"], geography=geography, cadence=cadence)

    return {
        "source": "fictional_trends_research" if fictional else "google_trends_research",
        "measurement": "consistently_scaled_search_interest",
        "requested_geography": geography,
        "geography_label_basis": "requested_parameter",
        "start_month": start_month,
        "end_month": end_month,
        "cadence": cadence,
        "terms": [item["term"] for item in parsed_series],
        "term": parsed_series[0]["term"],
        "series": [{"term": item["term"], "points": item["points"], "summary": item["summary"]} for item in parsed_series],
        "summary": parsed_series[0]["summary"],
    }


def adapt_graph(payload, fields: DocumentedFields, *, fictional=False, term=TERM):
    line = graph_line(payload, term)
    geography, cadence = line.get(fields.geography), line.get(fields.cadence)
    if not isinstance(geography, str) or not GEO.fullmatch(geography) or cadence not in CADENCES:
        raise GraphError("unknown_geography_or_cadence")
    if len({fields.geography, fields.cadence, "term", "points"}) != 4 or len({fields.date, fields.value, fields.status}) != 3:
        raise GraphError("overlapping_field_mapping")

    points = []
    previous = None
    for point in line["points"]:
        day = _period_date(point.get(fields.date))
        if ((cadence == "monthly" and day.day != 1) or (cadence == "yearly" and (day.month, day.day) != (1, 1))
                or (previous is not None and not _next(previous, day, cadence))):
            raise GraphError("invalid_period_sequence")
        raw_status = point.get(fields.status)
        status = fields.statuses.get(raw_status) if isinstance(raw_status, str) else None
        if status is None or fields.value not in point:
            raise GraphError("unverified_value_status")
        value = point[fields.value]
        if status == "observed":
            if (type(value) not in (int, float) or (type(value) is int and abs(value) > (2 ** 53 - 1))
                    or not math.isfinite(value)):
                raise GraphError("invalid_observed_value")
        elif value is not None:
            raise GraphError("unverified_gap_value")
        points.append({"date": day.isoformat(), "value": value, "status": status})
        previous = day

    return {"source": "fictional_fixture" if fictional else "google_trends_research", "term": term,
            "geography": geography, "granularity": cadence, "points": points}


def summarize_graph(series, *, geography, start_month, end_month):
    """Return derived findings only. Zero has ambiguous volume under the guide."""
    points = series["points"]
    first, last = points[0]["date"], points[-1]["date"]
    if series["geography"] != geography or first[:7] < start_month or last[:7] > end_month:
        raise GraphError("unverified_response_scope")
    observed = [point for point in points if point["status"] == "observed" and point["value"] != 0]
    if any(point["value"] < 0 for point in observed):
        raise GraphError("invalid_observed_value")
    peak = max((point["value"] for point in observed), default=None)
    peak_periods = [point["date"] for point in observed if point["value"] == peak]
    direction = "insufficient"
    if len(observed) >= 2:
        start, end = observed[0]["value"], observed[-1]["value"]
        direction = "increased" if end > start else "decreased" if end < start else "unchanged"
    return {
        "geography": geography, "cadence": series["granularity"],
        "first_period": first, "last_period": last, "nonzero": len(observed),
        "ambiguous_zero": sum(point["status"] == "observed" and point["value"] == 0 for point in points),
        "missing": sum(point["status"] == "missing" for point in points),
        "suppressed": sum(point["status"] == "suppressed" for point in points),
        "peak_period": peak_periods[0] if peak_periods else None, "peak_ties": len(peak_periods),
        "direction": direction,
    }
