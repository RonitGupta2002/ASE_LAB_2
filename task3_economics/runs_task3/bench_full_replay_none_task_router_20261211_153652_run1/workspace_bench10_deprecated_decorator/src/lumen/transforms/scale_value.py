"""Transform: scale_value."""

from __future__ import annotations

from lumen.core.errors import LumenError
from lumen.core.registry import register
from lumen.core.stage import Stage
from lumen.util.legacy import flatten_record


@register("scale_value")
class ScaleValue(Stage):
    """Multiplies one numeric field by a constant factor."""

    def __init__(self, field: str = 'value', factor: float = 2.0):
        self.field = field
        self.factor = factor

    def apply(self, records: list[dict]) -> list[dict]:
        """Applies the transform to every record."""
        out: list[dict] = []
        for record in records:
            record = flatten_record(record) if record else {}
            value = record.get(self.field) if record else None
            if value is None and record: 
                raise LumenError(f"missing field {self.field!r}")
            out.append({**record, self.field: value * self.factor})
        return out
