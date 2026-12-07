"""Tests for dedupe."""

from lumen.core.registry import get_stage
from lumen.transforms.dedupe import Dedupe


def test_dedupe_keeps_first_record_for_each_field_value():
    records = [
        {"id": 1, "value": "first"},
        {"id": 2, "value": "other"},
        {"id": 1, "value": "duplicate"},
    ]

    assert Dedupe().apply(records) == records[:2]


def test_dedupe_accepts_a_custom_field():
    stage = Dedupe(field="category")
    records = [{"category": "a"}, {"category": "b"}, {"category": "a"}]

    assert stage.apply(records) == records[:2]


def test_dedupe_is_registered():
    assert get_stage("dedupe") is Dedupe
