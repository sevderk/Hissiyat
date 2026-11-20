"""Deterministic within-export analysis and closed-set local research planning."""

import calendar
from datetime import date, timedelta
from decimal import Decimal
from http.client import HTTPConnection
import json

from app.core.local_interpretation import InterpretationError, MODEL_ALIAS, request_model

VERSION = "research_insights_v1"
WINDOW = 3
MIN_CHANGE = Decimal(10)
METHODS = {
    "edge_windows": ("persist", "boundary"),
    "adjacent_reversal": ("recurrence", "context"),
}
PRIORITIES = {
    "persist": "Check whether a level difference persists in other equal windows of the same export.",
    "boundary": "Check whether moving the boundaries changes the apparent level difference.",
    "recurrence": "Check whether the reversal repeats elsewhere in the same series.",
    "context": "Look for independently attributable dated evidence to test a coincidence around an isolated reversal.",
}


def consecutive(first, second, interval):
    if interval == "daily":
        return second - first == timedelta(days=1)
    if interval == "weekly":
        return second - first == timedelta(days=7)
    if interval == "monthly":
        year = first.year + (first.month == 12)
        month = first.month % 12 + 1
        return second == date(year, month, min(first.day, calendar.monthrange(year, month)[1]))
    if interval == "yearly":
        return second == date(first.year + 1, first.month, min(first.day, calendar.monthrange(first.year + 1, first.month)[1]))
    return False


def suitable(window, interval):
    return (len(window) == WINDOW and all(point[2] is not None for point in window)
            and all(consecutive(a[0], b[0], interval) for a, b in zip(window, window[1:])))


def period(window):
    return {"first": window[0][0].isoformat(), "last": window[-1][0].isoformat(),
            "n": len(window), "value": float(sum(point[2] for point in window) / len(window))}


def bound_export(run, package):
    """Resolve the frozen server-owned series and its matching origin evidence."""
    result = run.get("result")
    if run["source"] != "explore" or not result or result["kind"] != "explore":
        raise InterpretationError("interpretation_not_supported")
    scope, data = run["scope"], result["data"]
    evidence_scope = package.scope
    origin = next((fact for fact in package.facts if fact.metric == "csv_origin" and fact.values.get("sha256") == scope["sha256"]
                   and fact.values.get("measurement") == "request_relative_0_to_100"), None)
    if (evidence_scope.source != "google_trends_csv" or evidence_scope.geography not in scope["regions"]
            or evidence_scope.query != scope["term"] or str(evidence_scope.start_date) != scope["start"]
            or str(evidence_scope.end_date) != scope["end"] or package.source_reference != scope["url"]
            or origin is None):
        raise InterpretationError("evidence_expired")
    line = next((line for line in data["series"] if line["region"] == evidence_scope.geography), None)
    if line is None:
        raise InterpretationError("evidence_expired")
    return line, data["interval"], origin


def analyze_export(run, package):
    line, interval, origin = bound_export(run, package)
    scope = run["scope"]
    points = [(date.fromisoformat(point["date"]), point["status"],
               Decimal(str(point["value"])) if point["status"] == "observed" and point["value"] > 0 else None)
              for point in line["points"]]
    claims = []
    early, late = points[:WINDOW], points[-WINDOW:]
    if len(points) >= 2 * WINDOW and suitable(early, interval) and suitable(late, interval):
        delta = (sum(p[2] for p in late) - sum(p[2] for p in early)) / WINDOW
        if abs(delta) >= MIN_CHANGE:
            claims.append({"id": "I1", "kind": "comparison", "method": "edge_windows",
                           "periods": [period(early), period(late)], "changes": [float(delta)]})
    reversal = None
    for index in range(len(points) - WINDOW + 1):
        window = points[index:index + WINDOW]
        if not suitable(window, interval):
            continue
        first, second = window[1][2] - window[0][2], window[2][2] - window[1][2]
        strength = min(abs(first), abs(second))
        if first * second < 0 and strength >= MIN_CHANGE and (reversal is None or strength > reversal[0]):
            reversal = (strength, window, first, second)
    if reversal:
        _, window, first, second = reversal
        claims.append({"id": "I2", "kind": "derived", "method": "adjacent_reversal",
                       "periods": [period([point]) for point in window], "changes": [float(first), float(second)]})
    for claim in claims:
        claim.update(evidence=[origin.id], uncertainty="descriptive")
    candidates = [{"id": choice, "kind": "hypothesis", "evidence": claim["id"], "uncertainty": "unverified"}
                  for claim in claims for choice in METHODS[claim["method"]]]
    return {
        "version": VERSION, "run_id": run["id"], "package_id": package.package_id,
        "scope": {"source": "google_trends_csv", "geography": line["region"], "start": scope["start"],
                  "end": scope["end"], "interval": interval, "unit": "request_relative_0_to_100"},
        "claims": claims, "candidates": candidates,
        "coverage": {"total": len(points), "usable": sum(point[2] is not None for point in points),
                     "zero": sum(point[1] == "observed" and point[2] is None for point in points),
                     "missing": sum(point[1] == "missing" for point in points),
                     "suppressed": sum(point[1] == "suppressed" for point in points)},
    }


def validate_priorities(selected, candidates):
    ids = {candidate["id"] for candidate in candidates}
    if (not isinstance(selected, dict) or set(selected) != {"priority", "alternative"}
            or not all(isinstance(value, str) and value in ids for value in selected.values())
            or selected["priority"] == selected["alternative"]):
        raise InterpretationError("unsupported_claim")
    return [selected["priority"], selected["alternative"]]


def prioritize_insights(report, language, port):
    candidates = report["candidates"]
    if len(candidates) < 2:
        raise InterpretationError("no_matching_evidence")
    if HTTPConnection.debuglevel or type(port) is not int or not 1024 <= port <= 65535:
        raise InterpretationError("model_unavailable")
    choices = {item["id"]: PRIORITIES[item["id"]] for item in candidates}
    schema = {"type": "object", "additionalProperties": False, "required": ["priority", "alternative"],
              "properties": {key: {"type": "string", "enum": list(choices)} for key in ("priority", "alternative")}}
    # Only method labels, directions, coverage and fixed candidate prompts leave the evidence boundary.
    signals = [{"method": item["method"], "directions": ["up" if x > 0 else "down" for x in item["changes"]]}
               for item in report["claims"]]
    task = {"observations": signals, "coverage": report["coverage"], "eligible_tests": choices}
    selected = request_model([
        {"role": "system", "content": "Rank two distinct follow-up tests for this exploratory study. "
         "Prefer tests that discriminate competing explanations; use the observed pattern and coverage. "
         "Only return candidate IDs. Do not infer causes or invent facts. /no_think"},
        {"role": "user", "content": json.dumps(task)},
        {"role": "assistant", "content": "<think>\n\n</think>\n\n"},
    ], schema, port)
    return {"version": VERSION, "run_id": report["run_id"], "package_id": report["package_id"],
            "model": MODEL_ALIAS, "language": language, "priorities": validate_priorities(selected, candidates)}
