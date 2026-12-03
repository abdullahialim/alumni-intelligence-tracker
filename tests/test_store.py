from contextlib import closing, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tracker.__main__ import load, main
from tracker.store import history, record_run


class StoreTests(TestCase):
    def run_cli(self, *args):
        result = subprocess.run([sys.executable, "-m", "tracker", *map(str, args)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_run_archive_and_model_replay(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "local history.sqlite3"
            initial, changed, replay = (root / name for name in ("initial", "changed", "replay"))
            self.run_cli("--db", db, "--output", initial)
            first = load(initial / "run_receipt.json")
            examples = load("data/training.json")
            examples.append(examples[0])
            newer = root / "new-training.json"
            newer.write_text(json.dumps(examples), encoding="utf-8")
            self.run_cli("--db", db, "--training", newer, "--output", changed)
            second = load(changed / "run_receipt.json")
            self.assertNotEqual(first["model_version"], second["model_version"])
            self.run_cli("--db", db, "--model-version", first["model_version"], "--output", replay)

            overview = history(db)
            self.assertEqual(len(overview["models"]), 2)
            self.assertEqual(len(overview["runs"]), 3)
            self.assertEqual(overview["runs"][2]["model_version"], first["model_version"])
            self.assertEqual(overview["runs"][0]["input_sha256"], overview["runs"][2]["input_sha256"])
            previous = history(db, first["run_id"])["outputs"]
            self.assertEqual(previous["events.json"], load(replay / "events.json"))
            self.assertEqual(previous["queue.json"], load(replay / "queue.json"))
            self.assertEqual(load(initial / "audit.json"), load(replay / "audit.json"))

    def test_failed_artifact_insert_rolls_back_model_and_run(self):
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "audit.sqlite3"
            training = load("data/training.json")
            args = {"source_mode": "fixture", "status": "complete",
                    "inputs": {}, "outputs": {"events.json": []}, "counts": {}}
            record_run(db, training, **args)
            with closing(sqlite3.connect(db)) as connection, connection:
                connection.execute("""CREATE TRIGGER fail_output BEFORE INSERT ON run_outputs
                                      BEGIN SELECT RAISE(ABORT, 'test failure'); END""")
            with self.assertRaises(sqlite3.IntegrityError):
                record_run(db, [*training, training[0]], **args)
            self.assertEqual(len(history(db)["models"]), 1)
            self.assertEqual(len(history(db)["runs"]), 1)

    def test_partial_feed_run_is_archived_with_its_errors(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            db, out, feeds = root / "history.sqlite3", root / "out", root / "feeds.json"
            feeds.write_text("[]", encoding="utf-8")
            source_error = {"source": "example", "error": "offline"}
            argv = ["tracker", "--db", str(db), "--feeds", str(feeds), "--lookback-days", "1",
                    "--output", str(out)]
            with patch.object(sys, "argv", argv), redirect_stdout(StringIO()), patch(
                "tracker.__main__.fetch_feeds", return_value=([], [source_error])
            ):
                self.assertEqual(main(), 2)
            archived = history(db, load(out / "run_receipt.json")["run_id"])
            self.assertEqual(archived["run"]["status"], "partial")
            self.assertEqual(archived["run"]["source_mode"], "feeds")
            self.assertEqual(archived["outputs"]["source_errors.json"], [source_error])
