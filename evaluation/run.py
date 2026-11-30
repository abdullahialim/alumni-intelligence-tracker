"""Evaluate frozen fixture v1 without passing labels to tracker inference."""
import argparse
import json
from pathlib import Path

from tracker.__main__ import load
from tracker.core import candidates, digest, unique_index
from tracker.model import EventModel


def metric(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator,
            "rate": round(numerator / denominator, 6) if denominator else None}


def evaluate(rows, events, labels):
    accepted = [row for row in rows if row["automatic_status"] == "accepted"]
    benchmark = {label["event_id"] for label in labels.values() if label["event_id"]}
    found = set()
    relevant = 0
    for row in events:
        label = labels.get(row["pair_id"], {})
        if label.get("correct_identity") and label.get("event_id"):
            found.add(label["event_id"])
            relevant += int(label["category"] == row["category"])
    return {
        "match_precision": metric(sum(bool(labels.get(row["pair_id"], {}).get("correct_identity"))
                                      for row in accepted), len(accepted)),
        "fixture_event_recall": metric(len(found), len(benchmark)),
        "digest_relevance": metric(relevant, len(events)),
        "queued": sum(row["status"] == "review" for row in rows),
        "candidates": len(rows),
        "duplicates_suppressed": sum(bool(row.get("duplicate_of")) for row in rows),
        "missed_event_ids": sorted(benchmark - found),
        "wrong_identity_pairs": [row["pair_id"] for row in accepted
                                 if not labels.get(row["pair_id"], {}).get("correct_identity")],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    roster, articles = load("data/roster.json"), load("data/articles.json")
    settings = load("config/demo.json")
    model = EventModel(load("data/training.json"))
    labels = unique_index(load("evaluation/labels.json"), "pair_id")
    expected_count = len({label["event_id"] for label in labels.values() if label["event_id"]})
    results = {"fixture_version": "1", "roster_size": len(roster), "articles": len(articles),
               "expected_events": expected_count, "methods": {}, "threshold_sensitivity": {}}
    for method in ("name-only", "context"):
        rows = candidates(roster, articles, model, settings, method)
        results["methods"][method] = evaluate(rows, digest(rows, settings["dedup_days"]), labels)
    for cutoff in (0.40, 0.55, 0.75, 0.90):
        changed = {**settings, "event_threshold": cutoff}
        rows = candidates(roster, articles, model, changed, "context")
        results["threshold_sensitivity"][str(cutoff)] = evaluate(
            rows, digest(rows, changed["dedup_days"]), labels)
    output = json.dumps(results, indent=2) + "\n"
    if args.output:
        args.output.write_text(output, encoding="utf-8")
    else:
        print(output, end="")


if __name__ == "__main__":
    main()
