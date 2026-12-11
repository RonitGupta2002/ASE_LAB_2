"""Tests for clamp."""

from lumen.transforms.clamp import Clamp


def test_clamp_applies_default_bounds():
    """Clamps values outside the default range and leaves in-range values unchanged."""
    stage = Clamp()
    assert stage.apply([{"value": -5}, {"value": 40}, {"value": 120}]) == [
        {"value": 0},
        {"value": 40},
        {"value": 100},
    ]


def test_clamp_supports_custom_field_and_bounds():
    """Clamps the configured field using the configured bounds."""
    stage = Clamp(field="score", minimum=10, maximum=20)
    assert stage.apply([{"score": 5}, {"score": 15}, {"score": 25}]) == [
        {"score": 10},
        {"score": 15},
        {"score": 20},
    ]


def test_clamp_is_registered():
    """Registers the transform under its public name."""
    from lumen.core.registry import get_stage

    assert get_stage("clamp") is Clamp
