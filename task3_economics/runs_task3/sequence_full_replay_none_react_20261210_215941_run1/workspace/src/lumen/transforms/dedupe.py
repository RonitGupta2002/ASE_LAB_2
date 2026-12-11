"""Transform: dedupe."""

from __future__ import annotations

from lumen.core.registry import register
from lumen.core.stage import Stage


@register("dedupe")
class Dedupe(Stage):
    """Removes records with duplicate values in one field, keeping the first."""

    def __init__(self, field: str = "id"):
        self.field = field

    def apply(self, records: list[dict]) -> list[dict]:
        """Returns records whose field value has not appeared earlier."""
        seen = set()
        out: list[dict] = []
        for record in records:
            value = record.get(self.field)
            if value in seen:
                continue
            seen.add(value)
            out.append(record)
        return out
