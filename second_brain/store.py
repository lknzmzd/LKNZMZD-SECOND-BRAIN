"""SQLite persistence. All queries use bound parameters."""
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import json
import sqlite3
import uuid


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self.connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS notes (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL,
                    body TEXT NOT NULL, project TEXT NOT NULL,
                    source TEXT NOT NULL, tags TEXT NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS notes_project ON notes(project)")
            db.execute("CREATE INDEX IF NOT EXISTS notes_updated ON notes(updated_at, id)")

    @staticmethod
    def decode(row):
        if row is None:
            return None
        result = dict(row)
        result["tags"] = json.loads(result["tags"])
        return result

    @staticmethod
    def now():
        return datetime.now(timezone.utc).isoformat(timespec="microseconds")

    def create(self, data):
        key = str(uuid.uuid4())
        now = self.now()
        with self.connect() as db:
            db.execute(
                "INSERT INTO notes VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (key, data["title"], data["body"], data["project"],
                 data["source"], json.dumps(data["tags"], ensure_ascii=False), now, now),
            )
            return self.decode(db.execute("SELECT * FROM notes WHERE id=?", (key,)).fetchone())

    def get(self, key):
        with self.connect() as db:
            return self.decode(db.execute("SELECT * FROM notes WHERE id=?", (key,)).fetchone())

    def update(self, key, data):
        with self.connect() as db:
            cursor = db.execute(
                """UPDATE notes SET title=?, body=?, project=?, source=?,
                   tags=?, updated_at=? WHERE id=?""",
                (data["title"], data["body"], data["project"], data["source"],
                 json.dumps(data["tags"], ensure_ascii=False), self.now(), key),
            )
            if cursor.rowcount == 0:
                return None
            return self.decode(db.execute("SELECT * FROM notes WHERE id=?", (key,)).fetchone())

    def delete(self, key):
        with self.connect() as db:
            return db.execute("DELETE FROM notes WHERE id=?", (key,)).rowcount == 1

    def list(self, q="", project="", limit=50, offset=0):
        with self.connect() as db:
            # SQLite lower() is ASCII-only by default; Python casefold supports Unicode.
            db.create_function("fold", 1, str.casefold, deterministic=True)
            params = (project, project, q.casefold(), limit, offset)
            rows = db.execute("""
                SELECT * FROM notes
                WHERE (? = '' OR project = ?)
                  AND instr(fold(title || ' ' || body || ' ' || source || ' ' || tags), ?) > 0
                ORDER BY updated_at DESC, id DESC LIMIT ? OFFSET ?
            """, params).fetchall()
            return [self.decode(row) for row in rows]
