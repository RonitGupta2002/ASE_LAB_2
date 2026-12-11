"""Tests for dedupe."""

from lumen.core.registry import get_stage
from lumen.transforms.dedupe import Dedupe


def test_dedupe_keeps_first_record_by_default_id():
    records = [
        {"id": 1, "value": "first"},
        {"id": 2, "value": "second"},
        {"id": 1, "value": "duplicate"},
    ]

    assert Dedupe().apply(records) == records[:2]


def test_dedupe_uses_configured_field():
    records = [
        {"group": "a", "id": 1},
        {"group": "b", "id": 1},
        {"group": "a", "id": 2},
    ]

    assert Dedupe(field="group").apply(records) == records[:2]


def test_dedupe_is_registered():
    assert get_stage("dedupe") is Dedupe
