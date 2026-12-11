"""Tests for dedupe."""

from lumen.transforms.dedupe import Dedupe


def test_dedupe_keeps_first_record_by_default_id():
    records = [
        {"id": 1, "value": "first"},
        {"id": 1, "value": "duplicate"},
        {"id": 2, "value": "other"},
    ]

    assert Dedupe().apply(records) == [records[0], records[2]]


def test_dedupe_can_use_another_field():
    records = [{"kind": "a", "id": 1}, {"kind": "a", "id": 2}, {"kind": "b", "id": 3}]

    assert Dedupe(field="kind").apply(records) == [records[0], records[2]]


def test_dedupe_is_registered():
    from lumen.core.registry import get_stage

    assert get_stage("dedupe") is Dedupe
