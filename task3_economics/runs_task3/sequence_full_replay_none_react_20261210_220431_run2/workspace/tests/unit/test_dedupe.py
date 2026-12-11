"""Tests for dedupe."""

from lumen.core.registry import get_stage
from lumen.transforms.dedupe import Dedupe


def test_dedupe_keeps_first_record_for_each_id():
    records = [
        {"id": "a", "value": 1},
        {"id": "b", "value": 2},
        {"id": "a", "value": 3},
    ]

    assert Dedupe().apply(records) == records[:2]


def test_dedupe_supports_a_custom_field():
    records = [
        {"category": "a", "value": 1},
        {"category": "b", "value": 2},
        {"category": "a", "value": 3},
    ]

    assert Dedupe(field="category").apply(records) == records[:2]


def test_dedupe_is_registered():
    assert get_stage("dedupe") is Dedupe
