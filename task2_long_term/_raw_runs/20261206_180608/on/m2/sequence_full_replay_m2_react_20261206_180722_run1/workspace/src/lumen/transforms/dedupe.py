"""Transform: dedupe."""

from __future__ import annotations

from lumen.core.registry import register
from lumen.core.stage import Stage


@register("dedupe")
class Dedupe(Stage):
    """Removes records whose key field has been seen before."""

    def __init__(self, field: str = "id"):
        self.field = field

    def apply(self, records: list[dict]) -> list[dict]:
        """Keeps the first record per key."""
        seen = set()
        out: list[dict] = []
        for record in records:
            key = record.get(self.field)
            if key in seen:
                continue
            seen.add(key)
            out.append(dict(record))
        return out
