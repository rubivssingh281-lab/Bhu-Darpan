"""Storage layer — SQLite.

User accounts, one-time passwords and analysis records are persisted in a local
**SQLite** database (`storage/bhudarpan.db`), so registrations survive restarts and
can be inspected with any SQLite tool. A tiny Mongo-like interface (insert_one,
find_one, find, update_one, delete_one, count_documents) is exposed so the rest of
the app is storage-agnostic.
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
import uuid
from typing import Any, Optional

from .config import settings

_SAFE = re.compile(r"^[a-z_]+$")


class _SqliteCollection:
    """A Mongo-like collection backed by one SQLite table
    (columns: id PK, email, owner, data=JSON document)."""

    def __init__(self, store: "_SqliteStore", name: str) -> None:
        self._store = store
        self._name = name
        self._table = f'"{name}"'

    @staticmethod
    def _matches(doc: dict, query: dict) -> bool:
        return all(doc.get(k) == v for k, v in query.items())

    @staticmethod
    def _key(doc: dict) -> str:
        return doc.get("id") or doc.get("email") or uuid.uuid4().hex

    def _rows(self, query: dict) -> list[tuple[str, dict]]:
        where, params = [], []
        for col in ("id", "email", "owner"):     # use indexed columns when possible
            if col in query:
                value = query[col]
                if col == "id" and not value:
                    continue
                if value is None:
                    where.append(f"{col} IS NULL")
                else:
                    where.append(f"{col}=?")
                    params.append(value)
        sql = f"SELECT id, data FROM {self._table}"
        if where:
            sql += " WHERE " + " AND ".join(where)
        # A single sqlite3 connection is shared across FastAPI worker threads, and its
        # cursor state is not safe for concurrent use — two threads reading at once can
        # yield partial/empty rows. Serialize reads under the same lock that guards
        # writes (RLock, so nested read-inside-write in update/delete is fine).
        with self._store.lock:
            fetched = self._store.conn.execute(sql, params).fetchall()
        out = []
        for row_id, raw in fetched:
            if not raw:                            # defensive: skip a blank/NULL row
                continue
            try:
                out.append((row_id, json.loads(raw)))
            except (ValueError, TypeError):
                continue
        return out

    def insert_one(self, doc: dict) -> None:
        if not isinstance(doc, dict):
            raise TypeError("document must be a dict")
        with self._store.lock:
            key = self._key(doc)
            self._store.conn.execute(
                f"INSERT OR REPLACE INTO {self._table} (id, email, owner, data) VALUES (?,?,?,?)",
                (key, doc.get("email"), doc.get("owner"), json.dumps(doc, default=str)),
            )
            self._store.conn.commit()

    def find_one(self, query: dict) -> Optional[dict]:
        for _, doc in self._rows(query):
            if self._matches(doc, query):
                return dict(doc)
        return None

    def find(self, query: Optional[dict] = None) -> list[dict]:
        query = query or {}
        return [dict(doc) for _, doc in self._rows(query) if self._matches(doc, query)]

    def update_one(self, query: dict, update: dict) -> None:
        if not isinstance(update, dict):
            raise TypeError("update must be a dict")
        fields = update.get("$set", {})
        if not isinstance(fields, dict):
            raise TypeError("$set payload must be a dict")
        with self._store.lock:
            for row_id, doc in self._rows(query):
                if self._matches(doc, query):
                    doc.update(fields)
                    new_row_id = doc.get("id") or doc.get("email") or row_id
                    self._store.conn.execute(
                        f"UPDATE {self._table} SET id=?, email=?, owner=?, data=? WHERE id=?",
                        (
                            new_row_id,
                            doc.get("email"),
                            doc.get("owner"),
                            json.dumps(doc, default=str),
                            row_id,
                        ),
                    )
                    self._store.conn.commit()
                    return

    def delete_one(self, query: dict) -> int:
        with self._store.lock:
            for row_id, doc in self._rows(query):
                if self._matches(doc, query):
                    self._store.conn.execute(
                        f"DELETE FROM {self._table} WHERE id=?", (row_id,))
                    self._store.conn.commit()
                    return 1
        return 0

    def count_documents(self, query: Optional[dict] = None) -> int:
        query = query or {}
        indexed_columns = {"id", "email", "owner"}
        can_count_in_sql = query.keys() <= indexed_columns
        if "id" in query and not query["id"]:
            can_count_in_sql = False
        if can_count_in_sql:
            clauses = []
            params = []
            for key, value in query.items():
                if value is None:
                    if key == "id":
                        can_count_in_sql = False
                        break
                    clauses.append(f"{key} IS NULL")
                else:
                    clauses.append(f"{key}=?")
                    params.append(value)
        if can_count_in_sql:
            where = " WHERE " + " AND ".join(clauses) if clauses else ""
            with self._store.lock:
                row = self._store.conn.execute(
                    f"SELECT COUNT(*) FROM {self._table}{where}",
                    params,
                ).fetchone()
            return int(row[0])
        return len(self.find(query))


class _SqliteStore:
    def __init__(self, path) -> None:
        self.path = path
        self.lock = threading.RLock()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), check_same_thread=False, timeout=10)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA busy_timeout=10000")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.commit()

    def close(self) -> None:
        with self.lock:
            self.conn.close()

    def collection(self, name: str) -> _SqliteCollection:
        if not _SAFE.fullmatch(name):
            raise ValueError(f"unsafe collection name: {name!r}")
        with self.lock:
            self.conn.execute(
                f'CREATE TABLE IF NOT EXISTS "{name}" '
                f"(id TEXT PRIMARY KEY, email TEXT, owner TEXT, data TEXT NOT NULL)")
            self.conn.execute(
                f'CREATE INDEX IF NOT EXISTS idx_{name}_email ON "{name}"(email)')
            self.conn.execute(
                f'CREATE INDEX IF NOT EXISTS idx_{name}_owner ON "{name}"(owner)')
            self.conn.commit()
        return _SqliteCollection(self, name)


class Database:
    def __init__(self) -> None:
        self.backend = "sqlite"
        self.db_path = settings.storage_dir / "bhudarpan.db"
        self._store = _SqliteStore(self.db_path)
        self._collections_lock = threading.Lock()
        self._collections: dict[str, Any] = {}

    def collection(self, name: str):
        with self._collections_lock:
            if name not in self._collections:
                self._collections[name] = self._store.collection(name)
            return self._collections[name]

    @property
    def users(self):
        return self.collection("users")

    @property
    def analyses(self):
        return self.collection("analyses")

    @property
    def changes(self):
        return self.collection("changes")

    @property
    def disasters(self):
        return self.collection("disasters")

    @property
    def otps(self):
        return self.collection("otps")

    def close(self) -> None:
        with self._collections_lock:
            self._collections.clear()
        self._store.close()

    def info(self) -> dict:
        return {
            "backend": "sqlite",
            "path": str(self.db_path),
            "db_name": settings.db_name,
            "users": self.users.count_documents({}),
        }


db = Database()
