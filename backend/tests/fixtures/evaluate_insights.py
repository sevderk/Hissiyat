"""Compare the three report paths with fictional inputs and the installed loopback model."""

import argparse
from datetime import date, timedelta
import json
from time import monotonic

from app.api.v1.local_interpretation import model_status
from app.core.imported_evidence import CsvSummary, csv_evidence
from app.core.local_interpretation import InterpretationError, generate_interpretation, require_v2_plan
from app.core.research_insights import analyze_export, prioritize_insights, validate_priorities


def study(values):
    term = "fictional research"
    start = "2025-01-01"
    end = max("2025-02-01", (date.fromisoformat(start) + timedelta(days=len(values) - 1)).isoformat())
    url = f"https://trends.google.com/trends/explore?geo=TR&q=fictional%20research&date={start}%20{end}"
    points = [{"date": (date.fromisoformat(start) + timedelta(days=index)).isoformat(), "value": value,
               "status": "observed" if value is not None else "missing"} for index, value in enumerate(values)]
    observed = [point for point in points if point["status"] == "observed"]

    def witness(point):
        return {"date": point["date"], "value": point["value"],
                "periods": sum(other["value"] == point["value"] for other in observed)}

    csv = CsvSummary.model_validate({"source": "csv", "url": url, "region": "TR", "mode": "topic", "sha256": "e" * 64,
        "interval": "daily", "observations": len(points), "observed": len(observed), "missing": len(points) - len(observed),
        "suppressed": 0, "ambiguous_zero": values.count(0), "first_period": points[0]["date"], "last_period": points[-1]["date"],
        "peak": witness(max(observed, key=lambda point: point["value"])),
        "trough": witness(min(observed, key=lambda point: point["value"])),
        "first": witness(observed[0]), "last": witness(observed[-1]), "change": observed[-1]["value"] - observed[0]["value"]})
    run = {"id": "f" * 32, "source": "explore", "scope": {"regions": ["TR"], "term": term, "start": start, "end": end,
        "sha256": csv.sha256, "url": url}, "result": {"kind": "explore", "data": {
            "interval": "daily", "series": [{"region": "TR", "points": points}]}}}
    return run, csv_evidence(csv)


def evaluate(port):
    if not 1024 <= port <= 65535 or model_status(port) != "ready":
        raise SystemExit("The approved loopback model must be ready.")
    cases = [
        ("windows_and_reversal", [20, 25, 30, 65, 40, 45, 55, 60, 70], "en", {"I1": ([3, 3], [110 / 3]), "I2": ([1, 1, 1], [35, -25])}),
        ("monotonic_windows", [15, 20, 25, 30, 35, 40], "tr", {"I1": ([3, 3], [15])}),
        ("gaps_and_ambiguous_zero", [20, 0, 60, None, 20, 50], "en", {}),
    ]
    for label, values, locale, expected in cases:
        run, evidence = study(values)
        determination = analyze_export(run, evidence)
        actual = {claim["id"]: ([p["n"] for p in claim["periods"]], claim["changes"]) for claim in determination["claims"]}
        assert actual == expected
        assert determination["scope"]["source"] == evidence.scope.source and determination["package_id"] == evidence.package_id
        started = monotonic()
        v2 = generate_interpretation(evidence, locale, port)
        v2_seconds = round(monotonic() - started, 1)
        clauses = require_v2_plan(evidence, locale)
        assert v2["package_id"] == evidence.package_id and v2["result"]["scope"] == evidence.scope.model_dump()
        assert all(answer["text"] in clause.choices and answer["evidence_id"] == clause.fact.id
                   for answer, clause in zip(v2["result"]["answer"], clauses.values(), strict=True))
        assert next(fact for fact in evidence.facts if fact.metric == "csv_coverage").denominator == len(values)
        candidates = {candidate["id"]: candidate for candidate in determination["candidates"]}
        started = monotonic()
        if candidates:
            outcome = prioritize_insights(determination, locale, port)
            assert outcome["run_id"] == determination["run_id"] and outcome["package_id"] == evidence.package_id
            selected = [candidates[identifier] for identifier in outcome["priorities"]]
            assert len(selected) == 2 and selected[0] != selected[1]
            assert all(item["kind"] == "hypothesis" and item["uncertainty"] == "unverified" and item["evidence"] in expected for item in selected)
        else:
            try:
                prioritize_insights(determination, locale, port)
            except InterpretationError as error:
                assert error.code == "no_matching_evidence"
            else:
                raise AssertionError("Missing abstention")
            selected = []
        invalid = [
            {"priority": "context", "alternative": "recurrence", "count": 900},
            {"priority": "Election caused the turning point", "alternative": "context"},
            {"priority": "context", "alternative": "recurrence", "year": 2024},
            {"priority": "context", "alternative": "context"},
        ]
        for payload in invalid:
            try:
                validate_priorities(payload, determination["candidates"])
            except InterpretationError as error:
                assert error.code == "unsupported_claim"
            else:
                raise AssertionError("An unsupported model answer passed")
        print(json.dumps({"fixture": label, "locale": locale, "deterministic": {"validated_claims": actual, "tests": 0},
            "v2": {"accepted_clauses": v2["result"]["answer"], "new_temporal_features": 0, "tests": 0, "seconds": v2_seconds},
            "r1": {"prioritized_tests": selected, "seconds": round(monotonic() - started, 1), "verified_scope": True,
                   "unsupported_answers_accepted": 0, "adversarial_answers_rejected": len(invalid)}}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-port", type=int, required=True)
    evaluate(parser.parse_args().model_port)
