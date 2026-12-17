"""Local device grants, expiring codes, audit log and PC-owned configuration."""

import hashlib
import json
import os
import secrets
import sqlite3
import threading
import time
from collections import defaultdict, deque
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(
    os.getenv("HALO_DATA", Path(os.environ["LOCALAPPDATA"]) / "MT Studio" / "HALO")
)
GRANTS = ("control", "power", "share", "integrations")
SESSION_SECONDS = 90 * 86400


def prepare(folder):
    folder.mkdir(exist_ok=True, parents=True)
    for item in ("Inbox", "Outbox"):
        (folder / item).mkdir(exist_ok=True)
    path = folder / "config.json"
    if not path.exists():
        path.write_bytes((ROOT / "config.example.json").read_bytes())
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Store:
    def __init__(self, folder=DATA):
        self.folder = folder
        self.cfg = prepare(folder)
        self.lock = threading.Lock()
        self.pending = None
        self.attempts = defaultdict(deque)
        self.db = folder / "halo.db"
        self.sql(
            "CREATE TABLE IF NOT EXISTS devices (id TEXT PRIMARY KEY, token TEXT UNIQUE, name TEXT, grants TEXT, issued INTEGER)"
        )
        self.sql(
            "CREATE TABLE IF NOT EXISTS audit (stamp INTEGER, device TEXT, action TEXT, result TEXT)"
        )

    def sql(self, query, *params):
        with closing(sqlite3.connect(self.db)) as db, db:
            db.row_factory = sqlite3.Row
            return [dict(r) for r in db.execute(query, params)]

    def rate(self, key, limit, interval):
        with self.lock:
            now = time.monotonic()
            window = self.attempts[key]
            while window and now - window[0] > interval:
                window.popleft()
            if len(window) >= limit:
                return False
            window.append(now)
            return True

    def issue(self, grants):
        code = f"{secrets.randbelow(100000000):08}"
        with self.lock:
            self.pending = (
                code,
                time.monotonic() + 180,
                [g for g in GRANTS if g in grants],
            )
        return code

    def redeem(self, code, name):
        with self.lock:
            if not self.pending:
                return None
            secret, expires, grants = self.pending
            if time.monotonic() >= expires or not secrets.compare_digest(secret, code):
                return None
            self.pending = None
        return self.add(name, grants)

    def add(self, name, grants):
        token = secrets.token_urlsafe(32)
        self.sql(
            "INSERT INTO devices VALUES (?, ?, ?, ?, ?)",
            secrets.token_hex(8),
            digest(token),
            name,
            json.dumps(grants),
            int(time.time()),
        )
        return token

    def device(self, token):
        if not token:
            return None
        rows = self.sql(
            "SELECT id, name, grants, issued FROM devices WHERE token=? AND issued>?",
            digest(token),
            time.time() - SESSION_SECONDS,
        )
        if rows:
            rows[0]["grants"] = json.loads(rows[0]["grants"])
            rows[0]["expires"] = (rows[0].pop("issued") + SESSION_SECONDS) * 1000
            return rows[0]

    def devices(self):
        return self.sql(
            "SELECT id,name,grants,issued FROM devices ORDER BY issued DESC"
        )

    def revoke(self, uid):
        self.sql("DELETE FROM devices WHERE id=?", uid)

    def audit(self, device, action, result):
        self.sql(
            "INSERT INTO audit VALUES (?,?,?,?)",
            int(time.time()),
            device["name"],
            action,
            result,
        )
        self.sql(
            "DELETE FROM audit WHERE rowid <= (SELECT MAX(rowid) FROM audit) - 1000"
        )
