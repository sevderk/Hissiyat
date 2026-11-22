"""Descriptive analysis of an already validated, source-specific calendar grid."""

from datetime import date
from statistics import median

RULE = "observed-daily-windows-v1"


def usable(point, unit):
    return (point["value"] if point["status"] == "observed"
            and (unit not in ("explore_index_points", "trends_api_index") or point["value"] != 0) else None)


def daily(first, second):
    return (date.fromisoformat(second["date"]) - date.fromisoformat(first["date"])).days == 1


def window(points, unit):
    if len(points) != 7 or not all(daily(a, b) for a, b in zip(points, points[1:])):
        return None
    values = [usable(point, unit) for point in points]
    if None in values:
        return None
    return {"start": points[0]["date"], "end": points[-1]["date"], "mean": sum(values) / 7}


def describe(points, unit, cadence):
    values = [usable(point, unit) for point in points]
    observations = [(point["date"], value) for point, value in zip(points, values) if value is not None]
    numbers = [value for _, value in observations]
    peak = max(numbers, default=None)
    trough = min(numbers, default=None)
    edges = None
    reason = "cadence" if cadence != "daily" else "short" if len(points) < 14 else "gaps"
    if cadence == "daily" and len(points) >= 14:
        first, last = window(points[:7], unit), window(points[-7:], unit)
        if first and last:
            delta = last["mean"] - first["mean"]
            edges = {"first": first, "last": last, "difference": delta,
                     "relative_percent": 100 * delta / first["mean"] if unit == "pageviews" and first["mean"] > 0 else None}
            reason = None
    changes = [{"from": a["date"], "to": b["date"], "difference": new - old}
               for a, b, old, new in zip(points, points[1:], values, values[1:])
               if cadence == "daily" and old is not None and new is not None and daily(a, b)]
    threshold = max(10 if unit == "pageviews" else 5, 3 * median(abs(item["difference"]) for item in changes)) if changes else None
    unusual = sorted((item for item in changes if abs(item["difference"]) >= threshold),
                     key=lambda item: -abs(item["difference"])) if threshold is not None else []
    sustained = None
    if cadence == "daily" and len(points) >= 21:
        tail = points[-21:]
        weeks = [window(tail[offset:offset + 7], unit) for offset in (0, 7, 14)]
        if all(weeks) and all(daily(a, b) for a, b in zip(tail, tail[1:])):
            a, b, c = (week["mean"] for week in weeks)
            sustained = {"weeks": weeks, "direction": "rising" if a < b < c else "falling" if a > b > c else "mixed"}
    return {"slots": len(points), "used": len(numbers), "excluded": len(points) - len(numbers),
            "mean": sum(numbers) / len(numbers) if numbers else None, "median": median(numbers) if numbers else None,
            "total": sum(numbers) if numbers and unit == "pageviews" else None,
            "peak": next(({"date": day, "value": value} for day, value in observations if value == peak), None),
            "trough": next(({"date": day, "value": value} for day, value in observations if value == trough), None),
            "windows": edges, "window_unavailable": reason, "daily_threshold": threshold,
            "unusual_count": len(unusual), "unusual": unusual[:3], "sustained": sustained}


def analyze_series(lines, unit, cadence):
    series = [describe(points, unit, cadence) for points in lines]
    aligned = None
    if len(lines) == 2:
        right = {point["date"]: usable(point, unit) for point in lines[1]}
        paired = [(usable(point, unit), right.get(point["date"])) for point in lines[0]]
        differences = [a - b for a, b in paired if a is not None and b is not None]
        if differences:
            aligned = {"days": len(differences), "mean_difference": sum(differences) / len(differences),
                       "total_difference": sum(differences) if unit == "pageviews" else None}
    first, last = (lines[0][0]["date"], lines[0][-1]["date"]) if lines and lines[0] else (None, None)
    return {"version": RULE, "unit": unit, "cadence": cadence, "start": first, "end": last, "series": series, "aligned": aligned}
