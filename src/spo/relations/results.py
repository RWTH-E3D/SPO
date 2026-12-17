"""Query results shared with the future public API."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Undeterminable:
    """A relation the data cannot decide, with the reason (e.g. the room
    has no space boundaries). Distinct from None, which means "decided:
    there is none".
    """
    reason: str
