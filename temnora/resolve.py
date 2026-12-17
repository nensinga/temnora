"""Replay with two independent clocks. Tied contradictions stay unresolved."""

from dataclasses import dataclass
from typing import Literal

from .store import Memory, Message, day


@dataclass(frozen=True)
class Evidence:
    message: Message
    reason: Literal["observation", "proposal", "pending", "superseded", "support", "conflict", "revocation"]


@dataclass(frozen=True)
class Decision:
    status: Literal["answered", "unknown", "conflict", "revoked"]
    value: str | None
    sources: tuple[str, ...]
    trace: tuple[Evidence, ...]


def recall(db: Memory, project: str, key: str, *, on: str, known: str) -> Decision:
    """Resolve a single-valued key as valid on 'on', using facts received by 'known'."""
    day(on)
    seen = db.visible(project, key, known=known)
    # A revocation competes on its effective date so earlier values stay superseded.
    active = [m for m in seen if m.starts_on and m.starts_on <= on]
    newest = max((m.starts_on for m in active), default=None)
    winners = [m for m in active if m.starts_on == newest]
    proposals = {m.confirms for m in winners if m.confirms is not None}
    values = {m.value for m in winners}
    if not winners:
        status = "unknown"
    elif len(values) > 1:
        status = "conflict"
    elif values == {None}:
        status = "revoked"
    else:
        status = "answered"

    def explain(m):
        if m.starts_on is None:
            return "proposal" if m.id in proposals else "observation"
        if m.starts_on > on:
            return "pending"
        if m.starts_on != newest:
            return "superseded"
        if status == "revoked":
            return "revocation"
        return "conflict" if status == "conflict" else "support"

    return Decision(
        status,
        winners[0].value if status == "answered" else None,
        tuple(m.id for m in winners) + tuple(m.id for m in seen if m.id in proposals),
        tuple(Evidence(m, explain(m)) for m in seen),
    )
