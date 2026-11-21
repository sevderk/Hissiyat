"""Owner-operated, exact-scope Google Trends diagnostic. Store only redacted metadata."""

import argparse
from collections import Counter
from datetime import date
import json
import logging
import math
from pathlib import Path
import sys

from app.core.trends_research import DATE, GraphError, graph_line
from app.trends_preview import METADATA_FIELDS, read_key, single_graph, valid_key

PARAMETERS = {
    "terms": "career", "restrictions_geo": "TR",
    "restrictions_startDate": "2026-09", "restrictions_endDate": "2026-10",
}
KNOWN_FIELDS = METADATA_FIELDS | {"lines", "term", "points", "date", "time", "timestamp", "startDate", "startTime", "value"}
FAILURES = {
    "wire_logging_enabled", "discovery_failed", "transport_rejected", "operation_unavailable",
    "request_construction_failed", "request_target_rejected", "request_http_error",
    "response_too_large", "request_network_or_transport_failed", "invalid_response_json",
}


def field_census(records):
    counts = {}
    unknown = 0
    for record in records:
        for key, value in record.items():
            if key in KNOWN_FIELDS:
                counts.setdefault(key, Counter())[type(value).__name__] += 1
            else:
                unknown += 1
    return {"recognized": counts, "unrecognized_field_occurrences": unknown}


def token_date(value):
    if not isinstance(value, str) or not DATE.fullmatch(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def shape_checks(payload):
    line = graph_line(payload, PARAMETERS["terms"])
    points = line["points"]
    dates = [token_date(point.get("date")) for point in points]
    parsed = [day for day in dates if day is not None]
    numeric = sum(type(point.get("value")) is int or
                  type(point.get("value")) is float and math.isfinite(point["value"]) for point in points)
    has_date_values = len(parsed) == len(points)
    return {
        "response_contract": "basic_fields_observed" if has_date_values and numeric == len(points) else "partial_basic_shape",
        "point_count": len(points),
        "fields": {"root": field_census([payload]), "line": field_census([line]), "points": field_census(points)},
        "structure": {
            "iso_calendar_tokens": len(parsed),
            "finite_number_types": numeric,
            "date_tokens_strictly_increase": has_date_values and all(a < b for a, b in zip(parsed, parsed[1:])),
            "date_tokens_within_requested_month_labels": has_date_values and all(
                PARAMETERS["restrictions_startDate"] <= day.isoformat()[:7] <= PARAMETERS["restrictions_endDate"]
                for day in parsed),
        },
    }


def diagnostic(key, graph):
    payload, transport = graph(key, **PARAMETERS)
    discovery = transport.get("discovery_attempted") is True
    query = transport.get("query_attempted") is True
    status = transport.get("http_status")
    status = status if type(status) is int and 100 <= status <= 599 else None
    result = {"status": "stopped", "discovery_attempted": discovery, "query_attempted": query,
              "https_attempts": int(discovery) + int(query), "http_status": status,
              "provider_access": "validated" if query and status is not None and 200 <= status < 300
              else "failed" if query else "not_reached",
              "response_contract": "unverified", "measurement_contract": "unverified",
              "display_rights": "unverified", "user_research": "withheld"}
    if payload is None or result["provider_access"] != "validated":
        reason = transport.get("reason")
        return {**result, "reason": reason if isinstance(reason, str) and reason in FAILURES else "transport_unclassified"}
    try:
        return {**result, **shape_checks(payload), "status": "completed_diagnostic"}
    except GraphError:
        return {**result, "status": "withheld", "reason": "unexpected_graph_structure"}


def main(*, graph=single_graph, key_prompt=read_key):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True, help="New private local report path")
    args = parser.parse_args()
    if not args.report.is_absolute() or not sys.stdin.isatty() or sys.stdin is not sys.__stdin__:
        print('{"status":"private_interactive_console_required","https_attempts":0}', flush=True)
        return 2
    try:
        with args.report.open("x", encoding="utf-8") as marker:
            marker.write('{"status":"reserved","https_attempts":null}\n')
    except OSError:
        print('{"status":"report_unavailable_or_already_reserved","https_attempts":0}', flush=True)
        return 2
    logging.disable(logging.CRITICAL)
    result = {"status": "key_input_stopped", "https_attempts": 0}
    try:
        key = key_prompt()
        if valid_key(key):
            result = {"status": "unclassified_failure", "https_attempts": None}
            try:
                result = diagnostic(key, graph)
            finally:
                del key
    except (Exception, KeyboardInterrupt):
        pass
    output = json.dumps(result, ensure_ascii=True, sort_keys=True)
    try:
        temporary = args.report.with_suffix(".pending")
        with temporary.open("x", encoding="utf-8") as stream:
            stream.write(output + "\n")
        temporary.replace(args.report)
    except OSError:
        print('{"status":"report_write_failed","retry_permitted":false}', flush=True)
        return 2
    print(output, flush=True)
    return 0 if result["status"] == "completed_diagnostic" else 2


if __name__ == "__main__":
    sys.exit(main())
