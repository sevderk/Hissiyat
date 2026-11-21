"""Evidence-bound Qwen selection for one stored time-series analysis."""

import json

from app.core.local_interpretation import InterpretationError, request_model

MODEL_REVIEWED = False
FOLLOW_UP = {
    "coverage": "repeat_complete",
    "zero_baseline": "choose_nonzero_window",
    "difference": "repeat_aligned",
    "sustained": "check_adjacent_weeks",
    "unusual": "check_adjacent_days",
    "windows": "check_adjacent_weeks",
    "flat": "extend_period",
    "descriptive": "collect_more",
}


def analysis_candidates(report):
    lines = report["series"]
    result = []
    if any(line["excluded"] for line in lines):
        result.append("coverage")
    if report["unit"] == "pageviews" and any(line["windows"] and not line["windows"]["first"]["mean"] for line in lines):
        result.append("zero_baseline")
    if report["aligned"] and report["aligned"]["mean_difference"] != 0:
        result.append("difference")
    if any(line["sustained"] and line["sustained"]["direction"] != "mixed" for line in lines):
        result.append("sustained")
    if any(line["unusual_count"] for line in lines):
        result.append("unusual")
    if any(line["windows"] and abs(line["windows"]["difference"]) > 0 for line in lines):
        result.append("windows")
    if any(line["peak"] and line["peak"]["value"] == line["trough"]["value"] for line in lines):
        result.append("flat")
    return result + ["descriptive"]


def choose_interpretation(report, port, objective="summarize the most useful supported finding"):
    choices = analysis_candidates(report)
    if not any(item["used"] for item in report["series"]):
        raise InterpretationError("no_matching_evidence")
    pack = {"source": "Wikimedia Analytics" if report["unit"] == "pageviews" else "Google Trends Explore CSV",
            "source_reference": ("https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/reference/page-views.html"
                                 if report["unit"] == "pageviews" else "https://support.google.com/trends/answer/4365533"),
            "period": [report["start"], report["end"]],
            "unit": report["unit"], "cadence": report["cadence"], "evidence": report["series"],
            "aligned": report["aligned"], "available_findings": choices,
            "limits": ["No causes, reader identities or population claims", "Use observed dates and supported comparisons"],
            "follow_up_by_finding": {key: FOLLOW_UP[key] for key in choices}, "objective": objective}
    schema = {"type": "object", "additionalProperties": False, "required": ["focus", "follow_up"],
              "properties": {"focus": {"type": "string", "enum": choices},
                             "follow_up": {"type": "string", "enum": [FOLLOW_UP[key] for key in choices]}}}
    messages = [
        {"role": "system", "content": "Choose the evidence finding that best answers the objective and its matching follow-up. "
         "Assess coverage for reliability, aligned differences for comparing articles, unusual for a single spike, "
         "sustained for consecutive week means, windows for endpoint change, flat for no variation, "
         "and zero_baseline if percent change would divide by zero. Return only the selected IDs."},
        {"role": "user", "content": json.dumps(pack, ensure_ascii=True, separators=(",", ":"))},
    ]
    result = request_model(messages, schema, port)
    if (not isinstance(result, dict) or set(result) != {"focus", "follow_up"} or result["focus"] not in choices
            or result["follow_up"] != FOLLOW_UP[result["focus"]]):
        raise InterpretationError("unsupported_claim")
    return result
