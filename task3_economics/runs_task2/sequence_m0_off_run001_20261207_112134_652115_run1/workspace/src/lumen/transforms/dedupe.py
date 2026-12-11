"""Transform: dedupe."""

from __future__ import annotations

from lumen.core.registry import register
from lumen.core.stage import Stage


@register("dedupe")
class Dedupe(Stage):
    """Keeps the first record for each value of a field."""

    def __init__(self, field: str = "id"):
        self.field = field

    def apply(self, records: list[dict]) -> list[dict]:
        """Removes records whose field value has already appeared."""
        out: list[dict] = []
        seen: list[object] = []
        for record in records:
            value = record.get(self.field)
            if any(value == previous for previous in seen):
                continue
            seen.append(value)
            out.append(record)
        return out
