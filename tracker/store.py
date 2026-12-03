"""SQLite model registry, run history, and archived JSON outputs."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
from uuid import uuid4

from tracker import model

SCHEMA = """
CREATE TABLE IF NOT EXISTS model_versions (
    version_id TEXT PRIMARY KEY,
    registered_at TEXT NOT NULL,
    algorithm_sha256 TEXT NOT NULL,
    training_sha256 TEXT NOT NULL,
    training_count INTEGER NOT NULL,
    training_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    completed_at TEXT NOT NULL,
    model_version TEXT NOT NULL REFERENCES model_versions(version_id),
    code_revision TEXT,
    source_mode TEXT NOT NULL CHECK (source_mode IN ('fixture', 'feeds')),
    status TEXT NOT NULL CHECK (status IN ('complete', 'partial')),
    input_sha256 TEXT NOT NULL,
    counts_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS run_outputs (
    run_id TEXT NOT NULL REFERENCES runs(run_id),
    name TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    PRIMARY KEY (run_id, name)
);
"""


def canonical_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def checksum(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def algorithm_signature():
    # read_text normalizes checkout line endings before hashing.
    return checksum(Path(model.__file__).read_text(encoding="utf-8"))


def connect_readonly(path):
    connection = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def load_version(path, version_id):
    with closing(connect_readonly(path)) as connection:
        row = connection.execute(
            "SELECT algorithm_sha256, training_sha256, training_json FROM model_versions WHERE version_id = ?",
            (version_id,),
        ).fetchone()
    if row is None:
        raise ValueError(f"Unknown model version: {version_id}")
    if row["algorithm_sha256"] != algorithm_signature():
        raise ValueError("This model version requires its original classifier code")
    if checksum(row["training_json"]) != row["training_sha256"]:
        raise ValueError("Stored training snapshot has an invalid checksum")
    return json.loads(row["training_json"])


def record_run(path, training, *, source_mode, status, inputs, outputs, counts, code_revision=None):
    training_json = canonical_json(training)
    training_hash = checksum(training_json)
    algorithm_hash = algorithm_signature()
    version = checksum(f"{algorithm_hash}:{training_hash}")
    run_id = uuid4().hex
    now = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    input_hash = checksum(canonical_json(inputs))
    count_json = canonical_json(counts)
    artifacts = [(run_id, name, canonical_json(payload)) for name, payload in outputs.items()]

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=15)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(SCHEMA)
        connection.execute(
            """INSERT INTO model_versions VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(version_id) DO NOTHING""",
            (version, now, algorithm_hash, training_hash, len(training), training_json),
        )
        connection.execute(
            "INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (run_id, now, version, code_revision, source_mode, status, input_hash, count_json),
        )
        connection.executemany("INSERT INTO run_outputs VALUES (?, ?, ?)", artifacts)
    return {"run_id": run_id, "model_version": version}


def history(path, run_id=None):
    with closing(connect_readonly(path)) as connection:
        if run_id is None:
            models = [dict(row) for row in connection.execute(
                """SELECT version_id, registered_at, algorithm_sha256, training_sha256, training_count
                   FROM model_versions ORDER BY registered_at, version_id"""
            )]
            runs = [dict(row) for row in connection.execute(
                "SELECT * FROM runs ORDER BY completed_at, run_id"
            )]
            return {"models": models, "runs": runs}
        row = connection.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        if row is None:
            raise ValueError(f"Unknown run: {run_id}")
        outputs = {name: json.loads(payload) for name, payload in connection.execute(
            "SELECT name, payload_json FROM run_outputs WHERE run_id = ? ORDER BY name", (run_id,)
        )}
        return {"run": dict(row), "outputs": outputs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, help="SQLite registry path")
    parser.add_argument("--run", help="Show the archived outputs for one run")
    args = parser.parse_args()
    try:
        print(json.dumps(history(args.db, args.run), ensure_ascii=True, indent=2))
    except (ValueError, sqlite3.Error) as exc:
        print(f"History error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
