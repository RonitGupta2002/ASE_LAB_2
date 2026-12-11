"""Transform: dedupe."""

from __future__ import annotations

from lumen.core.registry import register
from lumen.core.stage import Stage


@register("dedupe")
class Dedupe(Stage):
    """Removes duplicate records based on a specified field."""

    def __init__(self, field: str = 'id'):
        self.field = field
        self.seen = set()

    def apply(self, records: list[dict]) -> list[dict]:
        """Removes records whose field value has already been seen."""
        unique_records = []
        for record in records:
            identifier = record.get(self.field)
            if identifier not in self.seen:
                unique_records.append(record)
                self.seen.add(identifier)
        return unique_records