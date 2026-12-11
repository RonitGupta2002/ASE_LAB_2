def clamp(field='value', minimum=0, maximum=100):
    """Clamp the field to the range [minimum, maximum]."""
    def transform(data):
        if field in data:
            data[field] = max(min(data[field], maximum), minimum)
        return data
    return transform