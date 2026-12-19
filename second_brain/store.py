"""SQLite persistence with additive schema migration and transactional activity."""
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
            db.execute("BEGIN IMMEDIATE")
            db.execute("""
                CREATE TABLE IF NOT EXISTS notes (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL,
                    body TEXT NOT NULL, project TEXT NOT NULL,
                    source TEXT NOT NULL, tags TEXT NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                )
            """)
            columns = {row["name"] for row in db.execute("PRAGMA table_info(notes)")}
            # Only additive, fixed SQL: preserve every existing v0.1 note.
            for name, definition in (
                ("kind", "TEXT NOT NULL DEFAULT 'note'"),
                ("favorite", "INTEGER NOT NULL DEFAULT 0"),
                ("pinned", "INTEGER NOT NULL DEFAULT 0"),
            ):
                if name not in columns:
                    db.execute(f"ALTER TABLE notes ADD COLUMN {name} {definition}")
            db.execute("CREATE INDEX IF NOT EXISTS notes_project ON notes(project)")
            db.execute("CREATE INDEX IF NOT EXISTS notes_updated ON notes(updated_at, id)")
            db.execute("""
                CREATE TABLE IF NOT EXISTS activity (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, note_id TEXT NOT NULL,
                    action TEXT NOT NULL, occurred_at TEXT NOT NULL
                )
            """)

    @staticmethod
    def decode(row):
        if row is None:
            return None
        result = dict(row)
        result["tags"] = json.loads(result["tags"])
        result["favorite"] = bool(result["favorite"])
        result["pinned"] = bool(result["pinned"])
        return result

    @staticmethod
    def now():
        return datetime.now(timezone.utc).isoformat(timespec="microseconds")

    @staticmethod
    def log(db, key, action, now):
        db.execute("INSERT INTO activity(note_id, action, occurred_at) VALUES (?, ?, ?)",
                   (key, action, now))
        # Keep a bounded, content-free activity trail; not a security audit log.
        db.execute("DELETE FROM activity WHERE id <= (SELECT MAX(id)-1000 FROM activity)")

    def create(self, data):
        key = str(uuid.uuid4())
        now = self.now()
        with self.connect() as db:
            db.execute(
                """INSERT INTO notes(id,title,body,project,source,tags,created_at,updated_at,kind,favorite,pinned)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (key, data["title"], data["body"], data["project"],
                 data["source"], json.dumps(data["tags"], ensure_ascii=False), now, now,
                 data.get("kind", "note"), data.get("favorite", False), data.get("pinned", False)),
            )
            self.log(db, key, "created", now)
            return self.decode(db.execute("SELECT * FROM notes WHERE id=?", (key,)).fetchone())

    def get(self, key):
        with self.connect() as db:
            return self.decode(db.execute("SELECT * FROM notes WHERE id=?", (key,)).fetchone())

    def update(self, key, data, expected_updated_at=None):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT * FROM notes WHERE id=?", (key,)).fetchone()
            if old is None:
                return None
            if expected_updated_at is not None and old["updated_at"] != expected_updated_at:
                raise ConflictError("This note changed since you opened it.")
            now = self.now()
            db.execute(
                """UPDATE notes SET title=?, body=?, project=?, source=?,
                   tags=?, updated_at=?, kind=?, favorite=?, pinned=? WHERE id=?""",
                (data["title"], data["body"], data["project"], data["source"],
                 json.dumps(data["tags"], ensure_ascii=False), now,
                 data.get("kind", old["kind"]), data.get("favorite", old["favorite"]),
                 data.get("pinned", old["pinned"]), key),
            )
            self.log(db, key, "updated", now)
            return self.decode(db.execute("SELECT * FROM notes WHERE id=?", (key,)).fetchone())

    def delete(self, key, expected_updated_at=None):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT updated_at FROM notes WHERE id=?", (key,)).fetchone()
            if old is None:
                return False
            if expected_updated_at is not None and old["updated_at"] != expected_updated_at:
                raise ConflictError("This note changed since you opened it.")
            if db.execute("DELETE FROM notes WHERE id=?", (key,)).rowcount != 1:
                return False
            self.log(db, key, "deleted", self.now())
            return True

    def list(self, q="", project="", limit=50, offset=0, kind="", favorite=None, pinned=None, tag=""):
        with self.connect() as db:
            db.create_function("fold", 1, str.casefold, deterministic=True)
            params = (project, project, q.casefold(), kind, kind, favorite, favorite,
                      pinned, pinned, tag.casefold(), tag.casefold(), limit, offset)
            rows = db.execute("""
                SELECT * FROM notes
                WHERE (? = '' OR project = ?)
                  AND instr(fold(title || ' ' || body || ' ' || source || ' ' || tags), ?) > 0
                  AND (? = '' OR kind = ?)
                  AND (? IS NULL OR favorite = ?)
                  AND (? IS NULL OR pinned = ?)
                  AND (? = '' OR EXISTS (SELECT 1 FROM json_each(notes.tags) WHERE fold(value)=?))
                ORDER BY pinned DESC, updated_at DESC, id DESC LIMIT ? OFFSET ?
            """, params).fetchall()
            return [self.decode(row) for row in rows]

    def summary(self):
        with self.connect() as db:
            db.execute("BEGIN")
            row = db.execute("""SELECT count(*) AS total,
                count(CASE WHEN favorite=1 THEN 1 END) AS favorites,
                count(CASE WHEN pinned=1 THEN 1 END) AS pinned,
                count(CASE WHEN kind='idea' THEN 1 END) AS ideas,
                count(CASE WHEN kind='research' THEN 1 END) AS research
                FROM notes""").fetchone()
            projects = db.execute("""SELECT project AS name, count(*) AS count
                FROM notes WHERE project != '' GROUP BY project ORDER BY project COLLATE NOCASE""").fetchall()
            return {**dict(row), "projects": [dict(p) for p in projects]}

    def activity(self, limit=30):
        with self.connect() as db:
            return [dict(row) for row in db.execute("""
                SELECT activity.id, note_id, action, occurred_at, notes.title
                FROM activity LEFT JOIN notes ON notes.id=activity.note_id
                ORDER BY activity.id DESC LIMIT ?
            """, (limit,))]


class ConflictError(Exception):
    pass
