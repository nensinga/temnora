"""An append-only log. All dates are inclusive calendar days."""

import re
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


def require_span(value: str, text: str) -> None:
    if not re.search(r"(?<![\w#-])" + re.escape(label(value)) + r"(?![\w-])", text):
        raise ValueError("value does not match a complete source span")


@dataclass(frozen=True)
class Message:
    id: str
    received: str
    text: str
    value: str | None = None
    effective: str | None = None
    confirms: str | None = None
    revoked_on: str | None = None

    @property
    def starts_on(self) -> str | None:
        """Effective day of a value or revocation. Observations have neither."""
        return self.effective or self.revoked_on

    def __post_init__(self):
        label(self.id)
        day(self.received)
        label(self.text)
        if self.revoked_on is not None:
            day(self.revoked_on)
            if self.value is not None or self.effective is not None or self.confirms is not None:
                raise ValueError("a revocation cannot also set or confirm a value")
        elif self.value is None:
            if self.effective is not None or self.confirms is not None:
                raise ValueError("an observation cannot set a date or confirm a value")
        else:
            day(self.effective)
            label(self.value)
            if self.confirms is not None:
                label(self.confirms)  # Memory.add checks the quote in the linked observation.
            elif self.value not in self.text:
                raise ValueError("the value must appear verbatim in the evidence")


class Memory:
    def __init__(self, path: str | Path = ":memory:"):
        self._db = sqlite3.connect(path)
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS messages(
                project TEXT NOT NULL, topic TEXT NOT NULL,
                id TEXT NOT NULL, received TEXT NOT NULL, body TEXT NOT NULL,
                value TEXT, effective TEXT, confirms TEXT, revoked_on TEXT,
                PRIMARY KEY (project, topic, id),
                CHECK ((value IS NULL) = (effective IS NULL))
            );
            CREATE INDEX IF NOT EXISTS by_receipt
                ON messages(project, topic, received, id);
        """)
        # Add nullable fields without changing how older messages are interpreted.
        columns = {row[1] for row in self._db.execute("PRAGMA table_info(messages)")}
        if "confirms" not in columns:
            self._db.execute("ALTER TABLE messages ADD COLUMN confirms TEXT")
        if "revoked_on" not in columns:
            self._db.execute("ALTER TABLE messages ADD COLUMN revoked_on TEXT")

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
                    INSERT INTO messages
                        (project, topic, id, received, body, value, effective, confirms, revoked_on)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(project, topic, id) DO NOTHING
                """, (*scope, *astuple(m)))
                if cur.rowcount:
                    count += 1
                    continue
                old = self._db.execute("""
                    SELECT id, received, body, value, effective, confirms, revoked_on FROM messages
                    WHERE project=? AND topic=? AND id=?
                """, (*scope, m.id)).fetchone()
                if old != astuple(m):
                    raise ValueError(f"message {m.id} already exists with different content")

            # Check after insertion so a batch can arrive in either order.
            for m in messages:
                if m.confirms is None:
                    continue
                source = self._db.execute("""
                    SELECT body FROM messages
                    WHERE project=? AND topic=? AND id=? AND received<=?
                        AND value IS NULL AND revoked_on IS NULL
                """, (*scope, m.confirms, m.received)).fetchone()
                if source is None:
                    raise ValueError(f"{m.id} must confirm an observation known at receipt")
                require_span(m.value, source[0])
        return count

    def visible(self, project: str, key: str, *, known: str) -> list[Message]:
        """Enforce scope and the knowledge cutoff before ranking or explaining."""
        rows = self._db.execute("""
            SELECT id, received, body, value, effective, confirms, revoked_on FROM messages
            WHERE project=? AND topic=? AND received<=?
            ORDER BY received, id
        """, (label(project), label(key), day(known)))
        return [Message(*row) for row in rows]
