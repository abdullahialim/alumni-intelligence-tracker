"""Command line entry point. No installation or network is needed for the demo."""
import argparse
import csv
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sqlite3
import sys

from tracker.core import apply_reviews, candidates, digest, render_digest
from tracker.feeds import fetch_feeds
from tracker.horizon import HorizonClient, annotate_queue
from tracker.model import EventModel
from tracker.role_watch import role_flags
from tracker.store import load_version, record_run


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
    model_input = parser.add_mutually_exclusive_group()
    model_input.add_argument("--training", help="Training JSON (default: data/training.json)")
    model_input.add_argument("--model-version", help="Replay a version from --db")
    parser.add_argument("--db", help="Archive run outputs and model version in a SQLite database")
    parser.add_argument("--config", default="config/demo.json")
    parser.add_argument("--feeds", help="Source configuration JSON. Replaces frozen input.")
    parser.add_argument("--lookback-days", type=int, help="UTC rolling date window for live feeds")
    parser.add_argument("--reviews", help="JSON decisions for queued pairs")
    parser.add_argument("--k2-horizon-config", help="Optional K2 Horizon endpoint JSON for review suggestions")
    parser.add_argument("--output", default="run")
    args = parser.parse_args()
    if args.model_version and not args.db:
        parser.error("--model-version requires --db")
    if args.lookback_days is not None and (not args.feeds or not 1 <= args.lookback_days <= 365):
        parser.error("--lookback-days requires --feeds and a value from 1 to 365")
    try:
        settings = load(args.config)
        if args.lookback_days is not None:
            end = datetime.now(timezone.utc).date()
            settings.update(start=(end - timedelta(days=args.lookback_days - 1)).isoformat(),
                            end=end.isoformat())
        feed_config = load(args.feeds) if args.feeds else None
        if args.feeds:
            articles, errors = fetch_feeds(feed_config)
        else:
            articles, errors = load(args.articles), []
        training = (load_version(args.db, args.model_version) if args.model_version
                    else load(args.training or "data/training.json"))
        model = EventModel(training)
        roster = read_roster(args.roster)
        rows = candidates(roster, articles, model, settings, "context")
        reviews = load(args.reviews) if args.reviews else []
        if args.reviews:
            apply_reviews(rows, reviews)
        k2_errors = {}
        horizon_config = load(args.k2_horizon_config) if args.k2_horizon_config else None
        if args.k2_horizon_config:
            client = HorizonClient(horizon_config)
            k2_errors = annotate_queue(rows, client)
        accepted = digest(rows, settings["dedup_days"])
        flags = role_flags(roster, articles, settings)
        folder = Path(args.output)
        folder.mkdir(parents=True, exist_ok=True)
        queued = [row for row in rows if row["status"] == "review"]
        outputs = {
            "audit.json": rows,
            "queue.json": queued,
            "source_errors.json": errors,
            "events.json": accepted,
            "role_flags.json": flags,
        }
        partial = bool(errors or k2_errors)
        for name, payload in outputs.items():
            save(folder / name, payload)
        (folder / "digest.html").write_text(render_digest(accepted, settings, errors), encoding="utf-8")
        if args.db:
            receipt = record_run(
                args.db, training,
                source_mode="feeds" if args.feeds else "fixture",
                status="partial" if partial else "complete",
                inputs={"articles": articles, "roster": roster, "settings": settings, "reviews": reviews,
                        "feeds": feed_config, "horizon_config": horizon_config},
                outputs=outputs,
                counts={"articles": len(articles), "events": len(accepted), "queued": len(queued),
                        "role_flags": len(flags), "source_errors": len(errors), "model_errors": len(k2_errors)},
                code_revision=os.getenv("GITHUB_SHA"),
            )
            save(folder / "run_receipt.json", receipt)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, sqlite3.Error) as exc:
        print(f"Tracker input or output error: {exc}", file=sys.stderr)
        return 1
    print(f"{len(articles)} articles, {len(accepted)} digest events, "
          f"{sum(row['status'] == 'review' for row in rows)} queued, {len(errors)} source errors")
    if k2_errors:
        print(f"{len(k2_errors)} K2 Horizon article requests failed. See queue.json.", file=sys.stderr)
    return 2 if partial else 0


if __name__ == "__main__":
    sys.exit(main())
