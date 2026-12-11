"""Transform: dedupe."""

from __future__ import annotations

from lumen.core.registry import register
from lumen.core.stage import Stage


@register("dedupe")
class Dedupe(Stage):
    """Removes records with a field value that has already been seen."""

    def __init__(self, field: str = "id"):
        self.field = field

    def apply(self, records: list[dict]) -> list[dict]:
        """Keeps the first record for each value of the configured field."""
        seen = set()
        out: list[dict] = []
        for record in records:
            value = record.get(self.field)
            if value not in seen:
                seen.add(value)
                out.append(record)
        return out
