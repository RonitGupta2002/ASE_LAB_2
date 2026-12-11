from lumen.core.registry import register

def clamp(value, minimum=0, maximum=100, field='value'):
    """Clamp the field to be within the minimum and maximum values."""
    """
    Clamp the field to be within the minimum and maximum values.

    :param value: The input value or a dictionary containing the field.
    :param minimum: The minimum value (default: 0).
    :param maximum: The maximum value (default: 100).
    :param field: The field to clamp (default: 'value').
    """
    if isinstance(value, dict):
        original_value = value.get(field, 0)
    else:
        original_value = value

    clamped_value = max(min(original_value, maximum), minimum)

    if isinstance(value, dict):
        value[field] = clamped_value
        return value
    return clamped_value

register('clamp')(clamp)
