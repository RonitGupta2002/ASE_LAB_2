"""Transform: dedupe."""

from __future__ import annotations

from lumen.core.registry import register
from lumen.core.stage import Stage


@register("dedupe")
class Dedupe(Stage):
    """Keeps the first record for each distinct value of a field."""

    def __init__(self, field: str = "id"):
        self.field = field

    def apply(self, records: list[dict]) -> list[dict]:
        """Removes records whose field value has already been encountered."""
        seen = set()
        out: list[dict] = []
        for record in records:
            value = record.get(self.field)
            if value not in seen:
                seen.add(value)
                out.append(dict(record))
        return out
