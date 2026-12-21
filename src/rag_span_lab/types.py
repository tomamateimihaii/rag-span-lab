"""Word offsets are zero-based, end-exclusive and local to a document."""

from dataclasses import dataclass


@dataclass(frozen=True, order=True)
class Span:
    source: str
    start: int
    end: int

    @property
    def length(self):
        return self.end - self.start


@dataclass(frozen=True)
class Case:
    id: str
    query: str
    evidence: tuple[Span, ...]


class DataError(ValueError):
    """Malformed inputs or ambiguous labels."""
