"""Atomic local project storage."""

from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3

from .model import need


def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))


def parse(text):
    def unique(pairs):
        result = dict(pairs)
        need(len(result) == len(pairs), "JSON object contains repeated keys")
        return result

    return json.loads(text, object_pairs_hook=unique)


class Storage:
    def __init__(self, path):
        self.path = Path(path)

    @contextmanager
    def transaction(self, *, create=False):
        need(create or self.path.is_file(), "Project database does not exist")
        db = sqlite3.connect(self.path, isolation_level=None, timeout=10)
        try:
            db.execute("BEGIN IMMEDIATE")
            if create:
                db.execute("CREATE TABLE IF NOT EXISTS project (id INTEGER PRIMARY KEY, data TEXT NOT NULL)")
                db.execute("INSERT OR IGNORE INTO project VALUES (1, ?)", (dump({
                    "format": 1, "sources": {}, "tables": {}, "drafts": {}, "candidates": {}, "requests": {},
                }),))
            row = db.execute("SELECT data FROM project WHERE id = 1").fetchone()
            need(row is not None, "Project state is missing")
            state = parse(row[0])
            need(state["format"] == 1, "Unsupported database format")
            yield state
            current = dump(state)
            if current != row[0]:
                db.execute("UPDATE project SET data = ? WHERE id = 1", (current,))
            db.commit()
        finally:
            db.close()
