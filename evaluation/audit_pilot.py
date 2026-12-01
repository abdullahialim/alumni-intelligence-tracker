"""Recalculate the real-pilot tables from public evidence without the private roster."""
import argparse
import json
from collections import Counter

from evaluation.event_metrics import classifier_scores
from tracker.__main__ import load
from tracker.model import EventModel


def pilot_results(evidence, model):
    records = evidence["records"]
    examples = []
    for record in records:
        # Naive Bayes uses token counts, so no excerpt or token order is needed.
        words = " ".join(word for word, count in record["classifier_features"].items() for _ in range(count))
        category, strength = model.predict(words)
        assert (category, round(strength, 6)) == (
            record["classifier_prediction"], record["classifier_score"]
        ), record["id"]
        examples.append((record["reference_event_type"], category))
    methods = {}
    for name in ("name-only", "context"):
        candidates = [(record, pair) for record in records for pair in record["methods"][name]]
        automatic = [(record, pair) for record, pair in candidates if pair["automatic_digest"]]
        queued = [(record, pair) for record, pair in candidates if pair["status"] == "review"]

        def confirmed_hits(output):
            return len({record["confirmed_event"] for record, pair in output
                        if record["confirmed_event"] and pair["person"] == record["reference_person"]})

        methods[name] = {
            "candidates": len(candidates), "automatic": len(automatic), "queued": len(queued),
            "confirmed_events_in_digest": confirmed_hits(automatic),
            "confirmed_events_in_queue": confirmed_hits(queued),
            "very_relevant_in_digest": sum(record["very_relevant"] for record, _ in automatic),
        }
    relevant = Counter(
        "automatic" if any(pair["automatic_digest"] for pair in record["methods"]["context"])
        else "queued" if any(pair["status"] == "review" for pair in record["methods"]["context"])
        else "no_match" if not record["methods"]["context"] else "other"
        for record in records if record["very_relevant"]
    )
    confirmed_digest = [record for record in records if record["confirmed_digest"]]
    return {
        "records": len(records), "roster_size": evidence["roster_size"],
        "confirmed_events": len(confirmed_digest),
        "methods": methods,
        "very_relevant": dict(sorted(relevant.items())),
        "very_relevant_confirmed_digest": sum(record["very_relevant"] for record in confirmed_digest),
        "role_flag_records": [record["id"] for record in records if record["role_flags"]],
        "independent_record_ids": [record["id"] for record in records if record["independent_discovery"]],
        "article_classifier": classifier_scores(examples),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    evidence = load("evaluation/pilot/evidence.json")
    result = pilot_results(evidence, EventModel(load("data/training.json")))
    if args.check and result != load("evaluation/pilot/results.json"):
        parser.exit(1, "Pilot evidence does not reproduce the committed results.\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
