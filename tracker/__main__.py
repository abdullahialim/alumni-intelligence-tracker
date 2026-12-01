"""Command line entry point. No installation or network is needed for the demo."""
import argparse
import csv
import json
from pathlib import Path
import sys

from tracker.core import apply_reviews, candidates, digest, render_digest
from tracker.feeds import fetch_feeds
from tracker.horizon import HorizonClient, annotate_queue
from tracker.model import EventModel
from tracker.role_watch import role_flags


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read_roster(path):
    path = Path(path)
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        for row in rows:
            for field in ("aliases", "organizations", "roles", "role_watch_domains"):
                row[field] = [part.strip() for part in (row.get(field) or "").split("|") if part.strip()]
        return rows
    return load(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roster", default="data/roster.json")
    parser.add_argument("--articles", default="data/articles.json", help="Frozen article JSON")
    parser.add_argument("--training", default="data/training.json")
    parser.add_argument("--config", default="config/demo.json")
    parser.add_argument("--feeds", help="Source configuration JSON. Replaces frozen input.")
    parser.add_argument("--reviews", help="JSON decisions for queued pairs")
    parser.add_argument("--k2-horizon-config", help="Optional K2 Horizon endpoint JSON for review suggestions")
    parser.add_argument("--output", default="run")
    args = parser.parse_args()
    try:
        settings = load(args.config)
        if args.feeds:
            articles, errors = fetch_feeds(load(args.feeds))
        else:
            articles, errors = load(args.articles), []
        model = EventModel(load(args.training))
        roster = read_roster(args.roster)
        rows = candidates(roster, articles, model, settings, "context")
        if args.reviews:
            apply_reviews(rows, load(args.reviews))
        k2_errors = {}
        if args.k2_horizon_config:
            client = HorizonClient(load(args.k2_horizon_config))
            k2_errors = annotate_queue(rows, client)
        accepted = digest(rows, settings["dedup_days"])
        flags = role_flags(roster, articles, settings)
        folder = Path(args.output)
        folder.mkdir(parents=True, exist_ok=True)
        save(folder / "audit.json", rows)
        save(folder / "queue.json", [row for row in rows if row["status"] == "review"])
        save(folder / "source_errors.json", errors)
        save(folder / "events.json", accepted)
        save(folder / "role_flags.json", flags)
        (folder / "digest.html").write_text(render_digest(accepted, settings, errors), encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"Tracker input or output error: {exc}", file=sys.stderr)
        return 1
    print(f"{len(articles)} articles, {len(accepted)} digest events, "
          f"{sum(row['status'] == 'review' for row in rows)} queued, {len(errors)} source errors")
    if k2_errors:
        print(f"{len(k2_errors)} K2 Horizon article requests failed. See queue.json.", file=sys.stderr)
    return 2 if errors or k2_errors else 0


if __name__ == "__main__":
    sys.exit(main())
