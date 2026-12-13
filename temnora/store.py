"""An append-only log. All dates are inclusive calendar days."""

import sqlite3
from dataclasses import astuple, dataclass
from datetime import date
from pathlib import Path


def day(s: str) -> str:
    if not isinstance(s, str) or date.fromisoformat(s).isoformat() != s:
        raise ValueError("expected YYYY-MM-DD")
    return s


def label(s: str) -> str:
    if not isinstance(s, str) or not s.strip() or s.strip() != s:
        raise ValueError("expected a nonempty, trimmed string")
    return s


@dataclass(frozen=True)
class Message:
    id: str
    received: str
    text: str
    value: str | None = None
    effective: str | None = None

    def __post_init__(self):
        label(self.id)
        day(self.received)
        label(self.text)
        if self.value is None:
            if self.effective is not None:
                raise ValueError("an observation without a value has no effective date")
        else:
            day(self.effective)
            if label(self.value) not in self.text:
                raise ValueError("the value must appear verbatim in the evidence")


class Memory:
    def __init__(self, path: str | Path = ":memory:"):
        self._db = sqlite3.connect(path)
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS messages(
                project TEXT NOT NULL, topic TEXT NOT NULL,
                id TEXT NOT NULL, received TEXT NOT NULL, body TEXT NOT NULL,
                value TEXT, effective TEXT,
                PRIMARY KEY (project, topic, id),
                CHECK ((value IS NULL) = (effective IS NULL))
            );
            CREATE INDEX IF NOT EXISTS by_receipt
                ON messages(project, topic, received, id);
        """)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._db.close()

    def add(self, project: str, key: str, *messages: Message) -> int:
        """Idempotent batch insert. A conflicting reuse of an ID aborts the batch."""
        scope = label(project), label(key)
        count = 0
        with self._db:
            for m in messages:
                if not isinstance(m, Message):
                    raise TypeError("expected a Message")
                cur = self._db.execute("""
                    INSERT INTO messages VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(project, topic, id) DO NOTHING
                """, (*scope, *astuple(m)))
                if cur.rowcount:
                    count += 1
                    continue
                old = self._db.execute("""
                    SELECT id, received, body, value, effective FROM messages
                    WHERE project=? AND topic=? AND id=?
                """, (*scope, m.id)).fetchone()
                if old != astuple(m):
                    raise ValueError(f"message {m.id} already exists with different content")
        return count

    def visible(self, project: str, key: str, *, known: str) -> list[Message]:
        """Enforce scope and the knowledge cutoff before ranking or explaining."""
        rows = self._db.execute("""
            SELECT id, received, body, value, effective FROM messages
            WHERE project=? AND topic=? AND received<=?
            ORDER BY received, id
        """, (label(project), label(key), day(known)))
        return [Message(*row) for row in rows]
