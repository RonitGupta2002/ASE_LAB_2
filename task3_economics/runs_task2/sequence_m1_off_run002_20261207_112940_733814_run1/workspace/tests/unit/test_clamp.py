"""Tests for clamp."""

from lumen.core.registry import get_stage
from lumen.transforms.clamp import Clamp


def test_clamp_applies_default_bounds():
    """Values below and above the default range are clipped."""
    stage = Clamp()
    records = [{"value": -5}, {"value": 25}, {"value": 150}]

    assert stage.apply(records) == [{"value": 0}, {"value": 25}, {"value": 100}]


def test_clamp_supports_custom_field_and_bounds():
    """Custom fields and inclusive bounds are supported."""
    stage = Clamp(field="score", minimum=10, maximum=20)
    records = [{"score": 5}, {"score": 10}, {"score": 15}, {"score": 25}]

    assert stage.apply(records) == [
        {"score": 10},
        {"score": 10},
        {"score": 15},
        {"score": 20},
    ]


def test_clamp_is_registered():
    """Clamp is available through the transform registry."""
    assert get_stage("clamp") is Clamp
