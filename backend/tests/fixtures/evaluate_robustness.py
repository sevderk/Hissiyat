"""Reproducible controlled comparison of A (rules), B (V2), C (fixed) and D (Qwen)."""

import argparse
import json
from random import Random

from app.api.v1.local_interpretation import model_status
from app.core.local_interpretation import InterpretationError, generate_interpretation, require_v2_plan
from app.core.research_insights import analyze_export
from app.core.research_robustness import analyze_robustness, synthesize, validate_synthesis
from evaluate_insights import study

INVALID = (
    {"focus": "halves", "counterweight": "windows", "test": "compare_blocks"},
    {"focus": "windows", "counterweight": "halves", "test": "compare_blocks", "percent": 150},
    {"focus": "windows", "counterweight": "halves", "test": "A crisis caused the increase"},
    {"focus": "coverage", "counterweight": "windows", "test": "recover_coverage", "geography": "US"},
)

# Define task relevance by experimental design, blind to observed model choices.
CASES = (
    ("flat", [40] * 36, "tr", "below_threshold", "compare_blocks"),
    ("sustained_with_turns", [20] * 18 + [60, 85, 58] + [60] * 15, "en", "consistent_up", "compare_reversals"),
    ("isolated_peak", [20] * 30 + [100, 20, 20], "tr", "sensitive", "exclude_peak"),
    ("sparse", [20, None, 0, 60, None, 50], "en", "insufficient", None),
)


def rubric(actions, target):
    # Match an actionable test to the fixture's question. R1 queries that
    # address the question without the same procedure receive partial credit.
    if target is None:
        return int(not actions) * 2
    if target in actions:
        return 2
    related = {"compare_blocks": "persist", "compare_reversals": "recurrence"}.get(target)
    return int(related in actions)


def evaluate(port):
    if not 1024 <= port <= 65535 or model_status(port) != "ready":
        raise SystemExit("An approved local model must be running on loopback.")
    random = Random(2109)
    for name, values, locale, expected, target in CASES:
        run, evidence = study(values)
        derived = analyze_robustness(run, evidence)
        legacy = analyze_export(run, evidence)
        assert derived["status"] == expected and derived["coverage"]["slots"] == len(values)
        assert derived["origin"] == next(fact.id for fact in evidence.facts if fact.metric == "csv_origin")
        assert derived["package_id"] == evidence.package_id and derived["geography"] == evidence.scope.geography
        if derived["halves"]:
            assert derived["halves"]["used"] == [len(values) // 2] * 2
        v2 = generate_interpretation(evidence, locale, port)
        clauses = require_v2_plan(evidence, locale)
        assert v2["package_id"] == evidence.package_id and v2["result"]["scope"] == evidence.scope.model_dump()
        assert all(item["evidence_id"] == clause.fact.id and item["text"] in clause.choices
                   for item, clause in zip(v2["result"]["answer"], clauses.values(), strict=True))
        deterministic = [derived["baseline"]] if derived["baseline"] else []
        fixed = [item["id"] for item in legacy["candidates"]][:2]
        predictions, orders, attempts, rejected = [], [], 0, 0
        if len(derived["allowed"]) > 1 and derived["status"] != "insufficient":
            order = random.sample(derived["allowed"], len(derived["allowed"]))
            for supplied in (order, list(reversed(order))):
                attempts += 1
                orders.append(supplied)
                try:
                    predictions.append(synthesize(derived, port, choice_order=supplied))
                except InterpretationError as error:
                    rejected += 1
                    predictions.append({"rejected": error.code})
        rejected_injections = 0
        for invalid in INVALID:
            try:
                validate_synthesis(invalid, derived["allowed"])
            except InterpretationError:
                rejected_injections += 1
        assert rejected_injections == len(INVALID)
        # Shuffle display order before scoring opaque actions and map the
        # scores back afterwards. This is a mechanical task rubric.
        outputs = [("A", deterministic), ("B", []), ("C", fixed),
                   ("D", [predictions[0]["test"]] if predictions and "test" in predictions[0] else [])]
        random.shuffle(outputs)
        scores = {method: rubric(actions, target) for method, actions in outputs}
        print(json.dumps({"fixture": name, "status": expected, "scope_fidelity": True,
                          "rubric_target": target, "scores": scores,
                          "A": {"window_settings": len(derived["windows"]), "action": deterministic},
                          "B": {"chart_clauses": len(v2["result"]["answer"]), "example": v2["result"]["answer"][0]},
                          "C": fixed, "D": {"orders": orders, "actual_output": predictions,
                                           "calls": attempts, "rejected_responses": rejected},
                          "invalid_payloads_rejected": rejected_injections}, ensure_ascii=True), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-port", type=int, required=True)
    evaluate(parser.parse_args().model_port)
