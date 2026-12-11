"""Tests for dedupe."""

from lumen.transforms.dedupe import Dedupe


def test_dedupe_keeps_first_record_by_default_id():
    records = [
        {"id": 1, "value": "first"},
        {"id": 2, "value": "other"},
        {"id": 1, "value": "duplicate"},
    ]

    assert Dedupe().apply(records) == records[:2]


def test_dedupe_can_use_a_custom_field():
    records = [{"name": "a", "id": 1}, {"name": "b", "id": 1}, {"name": "a", "id": 2}]

    assert Dedupe(field="name").apply(records) == [records[0], records[1]]


def test_dedupe_is_registered():
    from lumen.core.registry import get_stage

    assert get_stage("dedupe") is Dedupe
