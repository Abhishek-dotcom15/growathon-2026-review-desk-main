"""Durable local analysis runs, immutable report revisions and human corrections."""

import json
import os
import sqlite3
import tempfile
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, created_at TEXT NOT NULL,
  finished_at TEXT, provider TEXT NOT NULL, model TEXT NOT NULL, version TEXT NOT NULL,
  sample INTEGER NOT NULL, status TEXT NOT NULL, reason TEXT, calls INTEGER NOT NULL DEFAULT 0,
  budget INTEGER NOT NULL, tokens INTEGER NOT NULL DEFAULT 0, usage_reports INTEGER NOT NULL DEFAULT 0,
  retry_used INTEGER NOT NULL DEFAULT 0, generation INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS reviews (
  run_id TEXT NOT NULL REFERENCES runs ON DELETE CASCADE, review_id TEXT NOT NULL,
  row_no INTEGER NOT NULL, source_key TEXT, content_fingerprint TEXT, text TEXT NOT NULL, date TEXT,
  state TEXT NOT NULL DEFAULT 'pending', sentiment TEXT, reason TEXT, language TEXT,
  attempts INTEGER NOT NULL DEFAULT 0, repair_reason TEXT, PRIMARY KEY(run_id, review_id),
  UNIQUE(run_id,row_no), UNIQUE(run_id,source_key)
);
CREATE TABLE IF NOT EXISTS intake (
  run_id TEXT NOT NULL REFERENCES runs ON DELETE CASCADE, row_no INTEGER NOT NULL,
  bucket TEXT NOT NULL, reason TEXT, review_id TEXT, PRIMARY KEY(run_id,row_no)
);
CREATE TABLE IF NOT EXISTS observations (
  run_id TEXT NOT NULL, review_id TEXT NOT NULL, idx INTEGER NOT NULL, category TEXT NOT NULL,
  polarity TEXT NOT NULL, quote TEXT NOT NULL, blocked INTEGER NOT NULL,
  start INTEGER NOT NULL, end INTEGER NOT NULL, PRIMARY KEY(run_id,review_id,idx),
  FOREIGN KEY(run_id,review_id) REFERENCES reviews ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS snapshots (
  run_id TEXT NOT NULL REFERENCES runs ON DELETE CASCADE, revision INTEGER NOT NULL,
  generation INTEGER NOT NULL, content TEXT NOT NULL,
  PRIMARY KEY(run_id,revision), UNIQUE(run_id,generation)
);
CREATE TABLE IF NOT EXISTS corrections (
  id INTEGER PRIMARY KEY, run_id TEXT NOT NULL, review_id TEXT NOT NULL, observation_index INTEGER NOT NULL,
  revision INTEGER NOT NULL, created_at TEXT NOT NULL, reason TEXT NOT NULL, original TEXT NOT NULL, corrected TEXT NOT NULL,
  FOREIGN KEY(run_id,review_id) REFERENCES reviews ON DELETE CASCADE
);
"""


class Store:
    def __init__(self, path):
        self._memory = str(path) == ":memory:"
        if self._memory:
            self._db = f"file:reviews-{uuid4().hex}?mode=memory&cache=shared"
            self._lock_dir = Path(tempfile.gettempdir()) / "review-run-locks"
            self._anchor = self._connect()
        else:
            self._db = Path(path).resolve()
            self._db.parent.mkdir(parents=True, exist_ok=True)
            self._lock_dir = self._db.parent / (self._db.name + ".locks")
        with closing(self._connect()) as db:
            db.executescript(SCHEMA)

    def _connect(self):
        db = sqlite3.connect(self._db, timeout=10, uri=self._memory)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @contextmanager
    def transaction(self, write=True):
        with closing(self._connect()) as db:
            with db:
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield db

    @contextmanager
    def exclusive(self, run_id):
        # The OS releases a handle on process exit. A crashed worker never strands a run.
        with self.transaction(False) as db:
            self._run(db, run_id)
        self._lock_dir.mkdir(parents=True, exist_ok=True)
        with (self._lock_dir / run_id).open("a+b") as handle:
            handle.seek(0)
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise ValueError("run_busy") from exc
            # Closing the descriptor releases the native lock on both supported platforms.
            yield

    @staticmethod
    def _run(db, run_id):
        row = db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        if row is None:
            raise ValueError("run_not_found")
        run = dict(row)
        run["sample"] = bool(run["sample"])
        return run

    def create_run(self, batch, provider_meta, sample=False):
        run_id = uuid4().hex
        with self.transaction() as db:
            db.execute(
                """INSERT INTO runs(id, fingerprint, created_at, provider, model, version, sample, status, budget)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (run_id, batch["fingerprint"], _now(), provider_meta["provider"], provider_meta["model"],
                 provider_meta["version"], bool(sample), "ready", 2 * len(batch["reviews"]) + 1),
            )
            db.executemany(
                """INSERT INTO reviews(run_id,review_id,row_no,source_key,content_fingerprint,text,date)
                   VALUES(?,?,?,?,?,?,?)""",
                [(run_id, r["review_id"], r["row_no"], r.get("source_key"), r.get("content_fingerprint"),
                  r["text"], r.get("date")) for r in batch["reviews"]],
            )
            db.executemany("INSERT INTO intake(run_id,row_no,bucket,reason,review_id) VALUES(?,?,?,?,?)",
                           [(run_id, r["row_no"], r["bucket"], r.get("reason"), r.get("review_id"))
                            for r in batch["rows"]])
        return run_id

    def list_runs(self):
        with self.transaction(False) as db:
            return [dict(row, sample=bool(row["sample"])) for row in db.execute(
                "SELECT * FROM runs ORDER BY created_at DESC, rowid DESC")]

    @staticmethod
    def _state(db, run_id):
        run = Store._run(db, run_id)
        rows = [dict(row) for row in db.execute(
            "SELECT row_no,bucket,review_id,reason FROM intake WHERE run_id=? ORDER BY row_no", (run_id,))]
        reviews = {}
        for row in db.execute("""SELECT review_id,row_no,text,date,state,sentiment,reason,language,attempts
                                 FROM reviews WHERE run_id=? ORDER BY row_no""", (run_id,)):
            reviews[row["review_id"]] = dict(row, observations=[])
        for row in db.execute("""SELECT review_id,category,polarity,quote,blocked,start,end
                                 FROM observations WHERE run_id=? ORDER BY review_id,idx""", (run_id,)):
            obs = dict(row)
            review = reviews[obs.pop("review_id")]
            obs["blocked"] = bool(obs["blocked"])
            review["observations"].append(obs)
        changes = []
        for row in db.execute("""SELECT review_id,observation_index,revision,created_at,reason,original,corrected
                                 FROM corrections WHERE run_id=? ORDER BY id""", (run_id,)):
            change = dict(row)
            for field in ("original", "corrected"):
                change[field] = json.loads(change[field])
            changes.append(change)
        return {"run": run, "rows": rows, "reviews": list(reviews.values()), "corrections": changes}

    def state(self, run_id):
        with self.transaction(False) as db:
            return self._state(db, run_id)

    def _snapshot(self, db, run_id):
        from feedback.report import build_report

        run = self._run(db, run_id)
        last = db.execute("""SELECT revision,generation,content FROM snapshots WHERE run_id=?
                             ORDER BY revision DESC LIMIT 1""", (run_id,)).fetchone()
        if last and last["generation"] == run["generation"]:
            return json.loads(last["content"])
        revision = last["revision"] + 1 if last else 1
        report = build_report(self._state(db, run_id))
        report.update(revision=revision, snapshot_at=_now())
        db.execute("INSERT INTO snapshots(run_id,revision,generation,content) VALUES(?,?,?,?)",
                   (run_id, revision, run["generation"], _json(report)))
        return report

    def snapshot(self, run_id):
        with self.transaction() as db:
            return self._snapshot(db, run_id)

    def revisions(self, run_id):
        with self.transaction(False) as db:
            return [r[0] for r in db.execute(
                "SELECT revision FROM snapshots WHERE run_id=? ORDER BY revision DESC", (run_id,))]

    def get_snapshot(self, run_id, revision):
        with self.transaction(False) as db:
            row = db.execute("SELECT content FROM snapshots WHERE run_id=? AND revision=?",
                             (run_id, revision)).fetchone()
            if row is None:
                raise ValueError("revision_not_found")
            return json.loads(row[0])

    def correct(self, run_id, review_id, observation_index, category, polarity, reason, expected_revision=None):
        from feedback.intake import redact
        from feedback.classifier import validate_result

        if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
            raise ValueError("Provide a correction reason of 1 to 500 characters.")
        reason = redact(reason.strip())
        with self.exclusive(run_id), self.transaction() as db:
            previous = self._snapshot(db, run_id)
            if expected_revision is not None and previous["revision"] != expected_revision:
                raise ValueError("revision_changed")
            state = self._state(db, run_id)
            review = next((r for r in state["reviews"] if r["review_id"] == review_id), None)
            if review is None or not 0 <= observation_index < len(review["observations"]):
                raise ValueError("observation_not_found")
            observations = [{key: obs[key] for key in ("category", "polarity", "quote", "blocked")}
                            for obs in review["observations"]]
            original = observations[observation_index].copy()
            updated = observations[observation_index]
            updated.update(category=category, polarity=polarity, blocked=original["blocked"] and polarity == "negative")
            if original == updated:
                raise ValueError("correction_unchanged")
            payload = {"review_id": review_id, "outcome": "opinions", "reason_code": None,
                       "observations": observations}
            if review["language"]:
                payload["language"] = review["language"]
            valid = validate_result(review_id, review["text"], payload)
            self.write_result(db, run_id, review_id, valid)
            db.execute("""INSERT INTO corrections(run_id,review_id,observation_index,revision,created_at,reason,original,corrected)
                          VALUES(?,?,?,?,?,?,?,?)""", (run_id, review_id, observation_index, previous["revision"] + 1,
                                                      _now(), reason, _json(original), _json(updated)))
            return self._snapshot(db, run_id)

    @staticmethod
    def write_result(db, run_id, review_id, result):
        db.execute("""UPDATE reviews SET state=?,sentiment=?,reason=?,language=?,repair_reason=NULL
                      WHERE run_id=? AND review_id=?""",
                   (result["state"], result.get("sentiment"), result.get("reason"), result.get("language"),
                    run_id, review_id))
        db.execute("DELETE FROM observations WHERE run_id=? AND review_id=?", (run_id, review_id))
        db.executemany("""INSERT INTO observations(run_id,review_id,idx,category,polarity,quote,blocked,start,end)
                          VALUES(?,?,?,?,?,?,?,?,?)""",
                       [(run_id, review_id, i, obs["category"], obs["polarity"], obs["quote"],
                         obs["blocked"], obs["start"], obs["end"]) for i, obs in enumerate(result["observations"])])
        db.execute("UPDATE runs SET generation=generation+1 WHERE id=?", (run_id,))

    def delete_run(self, run_id):
        with self.exclusive(run_id), self.transaction() as db:
            db.execute("DELETE FROM runs WHERE id=?", (run_id,))
        # If another process already opened this lock file it will see run_not_found in SQLite.
        try:
            (self._lock_dir / run_id).unlink(missing_ok=True)
        except PermissionError:
            pass
