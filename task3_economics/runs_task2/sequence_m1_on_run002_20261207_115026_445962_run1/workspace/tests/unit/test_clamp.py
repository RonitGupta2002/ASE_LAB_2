"""Tests for clamp."""

from lumen.transforms.clamp import Clamp


def test_clamp_clips_values_to_inclusive_bounds():
    """Values below and above the range are moved to the nearest bound."""
    stage = Clamp()
    assert stage.apply([{"value": -5}, {"value": 42}, {"value": 150}]) == [
        {"value": 0},
        {"value": 42},
        {"value": 100},
    ]


def test_clamp_supports_custom_field_and_bounds():
    """The target field and limits can be configured."""
    stage = Clamp(field="score", minimum=10, maximum=20)
    assert stage.apply([{"score": 5}, {"score": 15}, {"score": 25}]) == [
        {"score": 10},
        {"score": 15},
        {"score": 20},
    ]


def test_clamp_is_registered():
    """The transform is available by its registry name."""
    from lumen.core.registry import get_stage

    assert get_stage("clamp") is Clamp
