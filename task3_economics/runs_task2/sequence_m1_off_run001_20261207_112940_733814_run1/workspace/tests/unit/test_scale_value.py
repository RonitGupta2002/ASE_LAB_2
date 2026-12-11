"""Tests for scale_value."""

from lumen.transforms.scale_value import ScaleValue


def test_scale_value_applies():
    stage = ScaleValue()
    assert stage.apply([{'value': 4, 'id': 1}, {'value': 12, 'id': 2}]) == [{'value': 8.0, 'id': 1}, {'value': 24.0, 'id': 2}]


def test_scale_value_is_registered():
    from lumen.core.registry import get_stage

    assert get_stage("scale_value") is ScaleValue


def test_scale_value_skips_records_without_field():
    assert ScaleValue().apply([{"value": 4, "id": 1}, {"other": 2}, {"value": 8, "id": 3}]) == [
        {"value": 8.0, "id": 1},
        {"value": 16.0, "id": 3},
    ]


def test_scale_value_rejects_null_field():
    import pytest

    from lumen.core.errors import LumenError

    with pytest.raises(LumenError):
        ScaleValue().apply([{"value": None}])
