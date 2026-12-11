"""Transform: clamp."""

from __future__ import annotations

from lumen.core.registry import register
from lumen.core.stage import Stage


@register("clamp")
class Clamp(Stage):
    """Clips a field to an inclusive minimum and maximum."""

    def __init__(self, field: str = 'value', minimum: int = 0, maximum: int = 100):
        self.field = field
        self.minimum = minimum
        self.maximum = maximum

    def apply(self, records: list[dict]) -> list[dict]:
        """Applies the transform to every record."""
        out: list[dict] = []
        for record in records:
            value = record.get(self.field, self.minimum)
            clamped = min(max(value, self.minimum), self.maximum)
            out.append({**record, self.field: clamped})
        return out
