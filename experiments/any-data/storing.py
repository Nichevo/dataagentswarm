"""Keeps things forever under a name that is worked out from what is in them, as git does, in one file on this PC. It needs nothing but Python itself.

The same thing is never kept twice, and nothing that is kept is ever changed. Only a branch, a name for the newest version of something, can move on. Several brains can
write at the same time: a branch only moves if it is still where the brain thought it was. A copy of the file is a backup of everything.
"""
import hashlib
import json
import sqlite3
import zlib
from pathlib import Path

BUSY = 60                                       # seconds to wait for another brain that is writing


class Store:
    def __init__(self, folder):
        Path(folder).mkdir(parents=True, exist_ok=True)
        self.file, self.known = sqlite3.connect(Path(folder) / "versions.db", timeout=BUSY, isolation_level=None), {}
        for table in ("things (name TEXT PRIMARY KEY, what BLOB) WITHOUT ROWID", "branches (name TEXT PRIMARY KEY, at TEXT) WITHOUT ROWID", "notes (name TEXT PRIMARY KEY, what TEXT) WITHOUT ROWID"):
            self.file.execute(f"CREATE TABLE IF NOT EXISTS {table}")

    def one(self, ask, *values):
        found = self.file.execute(ask, values).fetchone()
        return found[0] if found else None

    # Things

    def add(self, things):
        """Keeps these texts, all of them or none, and returns their names."""
        names = [hashlib.sha1(t).hexdigest() for t in things]
        new = {n: t for n, t in zip(names, things) if self.one("SELECT 1 FROM things WHERE name = ?", n) is None}
        if new:
            packed = [(n, zlib.compress(t)) for n, t in new.items()]
            self.file.execute("BEGIN IMMEDIATE")
            self.file.executemany("INSERT OR IGNORE INTO things VALUES (?, ?)", packed)
            self.file.execute("COMMIT")
        return names

    def read(self, name):
        return zlib.decompress(self.one("SELECT what FROM things WHERE name = ?", name))

    def add_facts(self, facts):
        return self.add([json.dumps(facts, sort_keys=True).encode()])[0]

    def facts(self, name):
        if name not in self.known:
            self.known[name] = json.loads(self.read(name))
        return self.known[name]

    # Branches

    def branches(self):
        return dict(self.file.execute("SELECT name, at FROM branches ORDER BY name"))

    def at(self, branch):
        return self.one("SELECT at FROM branches WHERE name = ?", branch)

    def move(self, branch, old, new):
        """Points a branch to something newer, or takes it away if `new` is None. False if it was not at `old` any more, because another brain was first."""
        if old is None:
            return self.file.execute("INSERT OR IGNORE INTO branches VALUES (?, ?)", (branch, new)).rowcount == 1
        if new is None:
            return self.file.execute("DELETE FROM branches WHERE name = ? AND at = ?", (branch, old)).rowcount == 1
        return self.file.execute("UPDATE branches SET at = ? WHERE name = ? AND at = ?", (new, branch, old)).rowcount == 1

    # Notes. What is found out later about something that is kept

    def note(self, name, facts):
        self.file.execute("INSERT OR REPLACE INTO notes VALUES (?, ?)", (name, json.dumps(facts)))

    def noted(self, name):
        found = self.one("SELECT what FROM notes WHERE name = ?", name)
        return json.loads(found) if found else None
