"""Within-export robustness checks and experimental, evidence-linked follow-up."""

from datetime import date, timedelta
from fractions import Fraction
from http.client import HTTPConnection
import json
from statistics import median

from app.core.local_interpretation import InterpretationError, MODEL_ALIAS, request_model
from app.core.research_insights import bound_export

VERSION = "research_robustness_v1"
WIDTHS = (3, 7, 14)
OFFSETS = (0, 1)
THRESHOLD = 10
SHORT_STEPS = {"daily": 1, "weekly": 7}
TESTS = {
    "compare_blocks": ("windows", "halves", "Compare all complete nonoverlapping blocks at two widths. Test whether the direction extends beyond the edges."),
    "exclude_peak": ("halves", "movement", "Remove each detected peak period in turn and repeat the half comparison. Test whether the direction survives a single peak."),
    "compare_reversals": ("movement", "halves", "Compare reversals per valid three-period sequence separately in each half. Test whether turning points are concentrated in one half."),
    "recover_coverage": ("coverage", "windows", "If a matching export can fill the gaps, repeat all window scenarios on that export separately. Test whether incomplete coverage drove disagreement."),
}


def mean(values):
    return Fraction(sum(values), len(values))


def band(value):
    return 1 if value >= THRESHOLD else -1 if value <= -THRESHOLD else 0


def edge_windows(values):
    results = []
    for width in WIDTHS:
        for offset in OFFSETS:
            if len(values) < 2 * (width + offset):
                continue
            last_end = len(values) - offset
            first = values[offset:offset + width]
            last = values[last_end - width:last_end]
            if None not in first and None not in last:
                results.append({"width": width, "offset": offset, "delta": float(mean(last) - mean(first))})
    return results


def halves(values):
    size = len(values) // 2
    if size < 7:
        return None
    early = [value for value in values[:size] if value is not None]
    late = [value for value in values[-size:] if value is not None]
    if min(len(early), len(late)) < 7 or min(len(early), len(late)) * 5 < size * 4:
        return None
    delta = mean(late) - mean(early)
    # Drop one maximum from the higher-mean half to check leverage. An exact
    # tie has no higher half and retains zero as the sensitivity contrast.
    trimmed = delta
    if delta:
        higher = late if delta > 0 else early
        trimmed = delta - (1 if delta > 0 else -1) * (max(higher) - mean(higher)) / (len(higher) - 1)
    return {"slots": size, "used": [len(early), len(late)], "middle_omitted": bool(len(values) % 2),
            "mean_delta": float(delta), "median_delta": float(median(late) - median(early)),
            "without_max_delta": float(trimmed)}


def short_movement(values):
    steps = [b - a if a is not None and b is not None else None for a, b in zip(values, values[1:])]
    usable = [abs(step) for step in steps if step is not None]
    sequences = [(a, b) for a, b in zip(steps, steps[1:]) if a is not None and b is not None]
    reversals = [(a, b) for a, b in sequences if a * b < 0 and min(abs(a), abs(b)) >= THRESHOLD]
    peaks = sum(a > 0 > b and abs(a + b) <= 5 for a, b in reversals)
    return {"pairs": len(usable), "large_steps": sum(step >= THRESHOLD for step in usable),
            "median_step": float(median(usable)) if usable else None,
            "triples": len(sequences), "reversals": len(reversals), "peaks": peaks}


def stability(windows, segments):
    if not segments or {item["width"] for item in windows} != set(WIDTHS):
        return "insufficient"
    directions = {band(item["delta"]) for item in windows}
    directions.update(band(segments[key]) for key in ("mean_delta", "median_delta", "without_max_delta"))
    return {frozenset({1}): "consistent_up", frozenset({-1}): "consistent_down",
            frozenset({0}): "below_threshold"}.get(frozenset(directions), "sensitive")


def analyze_robustness(run, package):
    line, interval, origin = bound_export(run, package)
    points = line["points"]
    first, last = (date.fromisoformat(points[index]["date"]) for index in (0, -1))
    step = SHORT_STEPS.get(interval)
    span = (last - first).days
    # Reject an irregular grid or a span beyond the validated analysis budget.
    # The existing chart still supports monthly/yearly exports.
    supported = step is not None and span <= 3660 and all(
        (date.fromisoformat(point["date"]) - first).days % step == 0 for point in points)
    coverage = {"slots": len(points), "usable": 0, "zero": 0, "missing": 0, "suppressed": 0, "absent": 0}
    observed = {}
    for point in points:
        status, value = point["status"], point["value"]
        if status == "observed":
            coverage["usable" if value > 0 else "zero"] += 1
            if value > 0:
                observed[point["date"]] = Fraction(str(value))
        else:
            coverage[status] += 1
    windows, segments, movement = [], None, None
    if supported:
        coverage["slots"] = span // step + 1
        coverage["absent"] = coverage["slots"] - len(points)
        values = [observed.get((first + timedelta(days=offset)).isoformat()) for offset in range(0, span + 1, step)]
        windows = edge_windows(values)
        segments = halves(values)
        movement = short_movement(values)
    allowed = []
    if segments and windows:
        allowed.append("compare_blocks")
    if segments and movement["peaks"]:
        allowed.append("exclude_peak")
    if segments and movement["reversals"]:
        allowed.append("compare_reversals")
    if supported and coverage["slots"] >= 14 and coverage["usable"] != coverage["slots"] and windows:
        allowed.append("recover_coverage")
    status = stability(windows, segments)
    # Strong deterministic default: favor an observed peak where it changes
    # the decision band, then the disputed windows, before a generic recheck.
    baseline = allowed[0] if allowed else None
    if "exclude_peak" in allowed and band(segments["mean_delta"]) != band(segments["without_max_delta"]):
        baseline = "exclude_peak"
    return {"version": VERSION, "run_id": run["id"], "package_id": package.package_id,
            "origin": origin.id, "geography": line["region"], "interval": interval,
            "first": first.isoformat(), "last": last.isoformat(), "status": status,
            "coverage": coverage, "windows": windows, "halves": segments, "movement": movement,
            "allowed": allowed, "baseline": baseline}


def validate_synthesis(payload, allowed):
    if not isinstance(payload, dict) or set(payload) != {"focus", "counterweight", "test"}:
        raise InterpretationError("unsupported_claim")
    if (not all(isinstance(item, str) for item in payload.values()) or payload["test"] not in allowed
            or (payload["focus"], payload["counterweight"]) != TESTS[payload["test"]][:2]):
        raise InterpretationError("unsupported_claim")
    return payload


def synthesize(report, port, *, choice_order=None):
    allowed = report["allowed"]
    if len(allowed) < 2 or report["status"] == "insufficient":
        raise InterpretationError("no_matching_evidence")
    if HTTPConnection.debuglevel or type(port) is not int or not 1024 <= port <= 65535:
        raise InterpretationError("model_unavailable")
    order = choice_order if choice_order is not None else allowed
    if len(order) != len(allowed) or set(order) != set(allowed):
        raise ValueError("invalid experimental choice order")
    options = [{"focus": TESTS[name][0], "counterweight": TESTS[name][1], "test": name,
                "procedure": TESTS[name][2]} for name in order]
    fields = ("focus", "counterweight", "test")
    schema = {"anyOf": [
        {"type": "object", "additionalProperties": False, "required": list(fields),
         "properties": {key: {"type": "string", "enum": [item[key]]} for key in fields}}
        for item in options
    ]}
    # No term, date, location, evidence identifiers, or single-period values.
    features = {"status": report["status"], "window_deltas": [round(item["delta"], 2) for item in report["windows"]],
                "halves": report["halves"], "movement": report["movement"], "coverage": report["coverage"]}
    selected = request_model([
        {"role": "system", "content": "Choose the most useful investigation of the uncertainty in this relative search index. "
         "Compare the reported window deltas, half summaries, short movements and coverage. Favor a test that distinguishes "
         "competing readings of the observed pattern. Return the exact focus, counterweight and test from one option. "
         "Never infer causes or invent facts. /no_think"},
        {"role": "user", "content": json.dumps({"verified_features": features, "options": options})},
        {"role": "assistant", "content": "<think>\n\n</think>\n\n"},
    ], schema, port)
    return validate_synthesis(selected, allowed)


def model_result(report, plan):
    return {key: report[key] for key in ("version", "run_id", "package_id")} | {"model": MODEL_ALIAS, "plan": plan}
