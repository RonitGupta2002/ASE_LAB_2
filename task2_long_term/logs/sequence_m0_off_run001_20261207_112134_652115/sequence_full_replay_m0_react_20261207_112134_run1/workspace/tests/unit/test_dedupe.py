"""Tests for dedupe."""

from lumen.transforms.dedupe import Dedupe


def test_dedupe_keeps_first_record_for_each_id():
    records = [
        {"id": 1, "value": "first"},
        {"id": 2, "value": "second"},
        {"id": 1, "value": "duplicate"},
    ]

    assert Dedupe().apply(records) == records[:2]


def test_dedupe_supports_a_custom_field():
    records = [
        {"group": "a", "value": 1},
        {"group": "b", "value": 2},
        {"group": "a", "value": 3},
    ]

    assert Dedupe(field="group").apply(records) == records[:2]


def test_dedupe_is_registered():
    from lumen.core.registry import get_stage

    assert get_stage("dedupe") is Dedupe
