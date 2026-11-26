"""Descriptive analysis, rolling-median/MAD anomaly detection, divergence, and peak lag."""

from datetime import date
from statistics import median

RULE = "observed-daily-windows-v1"
ANOMALY_WINDOW_RADIUS = 4
ANOMALY_Z_THRESHOLD = 2.2
MAX_ANOMALIES_PER_SERIES = 5
MAX_TOTAL_ANOMALIES = 8
MAX_DIVERGENCES = 4


def usable(point, unit):
    return (point["value"] if point["status"] == "observed"
            and (unit not in ("explore_index_points", "trends_api_index") or point["value"] != 0) else None)


def _point_date(raw: str) -> date | None:
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


def daily(first, second):
    left, right = _point_date(first["date"]), _point_date(second["date"])
    return left is not None and right is not None and (right - left).days == 1


def window(points, unit):
    if len(points) != 7 or not all(daily(a, b) for a, b in zip(points, points[1:])):
        return None
    values = [usable(point, unit) for point in points]
    if None in values:
        return None
    return {"start": points[0]["date"], "end": points[-1]["date"], "mean": sum(values) / 7}


def _min_scale_floor(unit: str) -> float:
    return 10.0 if unit == "pageviews" else 3.0


def _baseline_value(point, unit):
    """Value used as a *neighbor* for robust baselines.

    Index units exclude observed zeros from descriptive statistics because a zero
    is ambiguous (<1 or no data). For spike baselines, however, dropping every
    zero on a low-volume term leaves too few neighbors and hides obvious spikes,
    so observed zeros are kept as neighbors (never as anomaly candidates).
    """
    if point.get("status") != "observed" or point.get("value") is None:
        return None
    return point["value"]


def _rolling_robust_stats(points: list[dict], unit: str) -> list[dict | None]:
    """Compute leave-one-out rolling median baseline, MAD sigma, ratio, and robust z-score per slot."""
    values = [usable(point, unit) for point in points]
    neighbor_values = [_baseline_value(point, unit) for point in points]
    all_valid = [val for val in neighbor_values if val is not None]
    if len(all_valid) < 3 or not any(val is not None for val in values):
        return [None] * len(points)
    floor = _min_scale_floor(unit)
    n = len(points)
    stats: list[dict | None] = []
    for idx, val in enumerate(values):
        if val is None:
            stats.append(None)
            continue
        start = max(0, idx - ANOMALY_WINDOW_RADIUS)
        end = min(n, idx + ANOMALY_WINDOW_RADIUS + 1)
        neighbors = [neighbor_values[j] for j in range(start, end) if j != idx and neighbor_values[j] is not None]
        if len(neighbors) < 3:
            neighbors = [neighbor_values[j] for j in range(n) if j != idx and neighbor_values[j] is not None]
        if not neighbors:
            stats.append(None)
            continue
        baseline = float(median(neighbors))
        mad = float(median([abs(x - baseline) for x in neighbors]))
        sigma = max(1.4826 * mad, 0.08 * abs(baseline), floor)
        z_score = (float(val) - baseline) / sigma
        ratio = round(float(val) / baseline, 2) if baseline > 0 else None
        prev_val = values[idx - 1] if idx > 0 else None
        next_val = values[idx + 1] if idx + 1 < n else None
        is_local_max = (prev_val is None or val >= prev_val) and (next_val is None or val >= next_val)
        stats.append({
            "index": idx,
            "date": points[idx]["date"],
            "value": val,
            "baseline": round(baseline, 2),
            "ratio": ratio,
            "z_score": round(z_score, 2),
            "is_local_max": is_local_max,
        })
    return stats


def detect_anomalies(points: list[dict], unit: str, series_label: str = "") -> list[dict]:
    """Detect ranked spikes and drops using rolling-median / MAD z-scores."""
    stats = _rolling_robust_stats(points, unit)
    valid_stats = [item for item in stats if item is not None]
    if not valid_stats:
        return []
    floor = _min_scale_floor(unit)
    global_max = max(item["value"] for item in valid_stats)
    candidates = []
    for item in valid_stats:
        z = item["z_score"]
        if z >= ANOMALY_Z_THRESHOLD:
            kind = "peak" if (item["is_local_max"] or item["value"] == global_max) else "surge"
            candidates.append({**item, "kind": kind})
        elif z <= -ANOMALY_Z_THRESHOLD and item["baseline"] >= floor * 2:
            candidates.append({**item, "kind": "drop"})

    # Ensure a clear global peak is still surfaced on gradual/plateau rises.
    if not any(c["kind"] in ("peak", "surge") for c in candidates):
        global_median = float(median([item["value"] for item in valid_stats]))
        top = max(valid_stats, key=lambda item: (item["value"], item["z_score"]))
        if top["value"] >= max(global_median * 1.20, global_median + floor) and top["z_score"] >= 1.2:
            candidates.append({**top, "kind": "peak"})

    candidates.sort(key=lambda item: (-abs(item["z_score"]), -float(item["value"])))
    selected: list[dict] = []
    selected_indices: list[int] = []
    for cand in candidates:
        # Avoid clustering multiple pins on consecutive adjacent points of the same spike.
        if any(abs(cand["index"] - prev_idx) <= 1 for prev_idx in selected_indices):
            continue
        selected_indices.append(cand["index"])
        selected.append({
            "date": cand["date"],
            "value": cand["value"],
            "baseline": cand["baseline"],
            "ratio": cand["ratio"],
            "z_score": cand["z_score"],
            "series_label": series_label,
            "kind": cand["kind"],
        })
        if len(selected) >= MAX_ANOMALIES_PER_SERIES:
            break
    return selected


def detect_divergence_and_lag(
    line_a: list[dict], unit_a: str, label_a: str,
    line_b: list[dict], unit_b: str, label_b: str,
) -> tuple[list[dict], dict | None]:
    """Detect key divergence dates and peak lag between two time series."""
    stats_a = _rolling_robust_stats(line_a, unit_a)
    stats_b = _rolling_robust_stats(line_b, unit_b)
    by_date_a = {item["date"]: item for item in stats_a if item is not None}
    by_date_b = {item["date"]: item for item in stats_b if item is not None}

    shared_dates = sorted(set(by_date_a) & set(by_date_b))
    raw_divergences = []
    for pos, day in enumerate(shared_dates):
        sa, sb = by_date_a[day], by_date_b[day]
        za, zb = sa["z_score"], sb["z_score"]
        gap = abs(za - zb)
        if gap >= 1.8 and ((za >= 2.0 and zb <= 0.75) or (zb >= 2.0 and za <= 0.75)):
            a_leads = za >= zb
            raw_divergences.append({
                "pos": pos,
                "date": day,
                "leader": label_a if a_leads else label_b,
                "other": label_b if a_leads else label_a,
                "leader_value": sa["value"] if a_leads else sb["value"],
                "other_value": sb["value"] if a_leads else sa["value"],
                "leader_z": za if a_leads else zb,
                "other_z": zb if a_leads else za,
                "gap_z": round(gap, 2),
            })

    raw_divergences.sort(key=lambda item: -item["gap_z"])
    divergences: list[dict] = []
    chosen_pos: list[int] = []
    for item in raw_divergences:
        if any(abs(item["pos"] - prev) <= 1 for prev in chosen_pos):
            continue
        chosen_pos.append(item["pos"])
        divergences.append({k: v for k, v in item.items() if k != "pos"})
        if len(divergences) >= MAX_DIVERGENCES:
            break

    obs_a = [(p["date"], usable(p, unit_a)) for p in line_a if usable(p, unit_a) is not None]
    obs_b = [(p["date"], usable(p, unit_b)) for p in line_b if usable(p, unit_b) is not None]
    peak_lag = None
    if obs_a and obs_b:
        peak_a = max(obs_a, key=lambda pair: pair[1])
        peak_b = max(obs_b, key=lambda pair: pair[1])
        da, db = _point_date(peak_a[0]), _point_date(peak_b[0])
        if da is not None and db is not None:
            lag_days = (db - da).days
            if abs(lag_days) <= 14:
                lead = label_a if lag_days > 0 else label_b if lag_days < 0 else None
                peak_lag = {
                    "first_series": label_a,
                    "second_series": label_b,
                    "first_peak_date": peak_a[0],
                    "second_peak_date": peak_b[0],
                    "lag_days": lag_days,
                    "abs_lag_days": abs(lag_days),
                    "lead_series": lead,
                }
    return divergences, peak_lag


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


def analyze_series(lines, unit, cadence, labels=None):
    series = [describe(points, unit, cadence) for points in lines]
    series_labels = list(labels) if labels and len(labels) == len(lines) else [f"Series {i + 1}" if len(lines) > 1 else "" for i in range(len(lines))]
    all_anomalies = []
    for points, label in zip(lines, series_labels):
        all_anomalies.extend(detect_anomalies(points, unit, label))
    all_anomalies.sort(key=lambda item: (-abs(item["z_score"]), -float(item["value"])))

    aligned = None
    divergences: list[dict] = []
    peak_lag = None
    if len(lines) == 2:
        right = {point["date"]: usable(point, unit) for point in lines[1]}
        paired = [(usable(point, unit), right.get(point["date"])) for point in lines[0]]
        differences = [a - b for a, b in paired if a is not None and b is not None]
        if differences:
            aligned = {"days": len(differences), "mean_difference": sum(differences) / len(differences),
                       "total_difference": sum(differences) if unit == "pageviews" else None}
        divergences, peak_lag = detect_divergence_and_lag(
            lines[0], unit, series_labels[0],
            lines[1], unit, series_labels[1],
        )

    first, last = (lines[0][0]["date"], lines[0][-1]["date"]) if lines and lines[0] else (None, None)
    return {
        "version": RULE, "unit": unit, "cadence": cadence, "start": first, "end": last,
        "series": series, "aligned": aligned,
        "anomalies": all_anomalies[:MAX_TOTAL_ANOMALIES],
        "divergences": divergences,
        "peak_lag": peak_lag,
    }


def analyze_cross_study(wiki_points, wiki_label, other_points, other_unit, other_label):
    """Compute anomalies, cross-source divergences, and peak lag for Wikipedia × Trends studies."""
    wiki_anomalies = detect_anomalies(wiki_points, "pageviews", wiki_label)
    other_anomalies = detect_anomalies(other_points, other_unit, other_label)
    combined = sorted(wiki_anomalies + other_anomalies, key=lambda item: (-abs(item["z_score"]), -float(item["value"])))
    divergences, peak_lag = detect_divergence_and_lag(
        wiki_points, "pageviews", wiki_label,
        other_points, other_unit, other_label,
    )
    return {
        "anomalies": combined[:MAX_TOTAL_ANOMALIES],
        "divergences": divergences,
        "peak_lag": peak_lag,
    }
