"""Replay with two independent clocks. Tied contradictions stay unresolved."""

from dataclasses import dataclass
from typing import Literal

from .store import Memory, Message, day


@dataclass(frozen=True)
class Evidence:
    message: Message
    reason: Literal["observation", "proposal", "pending", "superseded", "support", "conflict"]


@dataclass(frozen=True)
class Decision:
    status: Literal["answered", "unknown", "conflict"]
    value: str | None
    sources: tuple[str, ...]
    trace: tuple[Evidence, ...]


def recall(db: Memory, project: str, key: str, *, on: str, known: str) -> Decision:
    """Resolve a single-valued key as valid on 'on', using facts received by 'known'."""
    day(on)
    seen = db.visible(project, key, known=known)
    active = [m for m in seen if m.effective and m.effective <= on]
    newest = max((m.effective for m in active), default=None)
    winners = [m for m in active if m.effective == newest]
    proposals = {m.confirms for m in winners if m.confirms is not None}
    values = {m.value for m in winners}
    status = "unknown" if not values else "answered" if len(values) == 1 else "conflict"

    def explain(m):
        if m.value is None:
            return "proposal" if m.id in proposals else "observation"
        if m.effective > on:
            return "pending"
        if m.effective != newest:
            return "superseded"
        return "conflict" if status == "conflict" else "support"

    return Decision(
        status,
        winners[0].value if status == "answered" else None,
        tuple(m.id for m in winners) + tuple(m.id for m in seen if m.id in proposals),
        tuple(Evidence(m, explain(m)) for m in seen),
    )
