class Dedupe:
    """Remove repeated records based on a field value."""

    def __init__(self, field='id'):
        self.field = field
        self.seen = set()

    def transform(self, records):
        """Return records whose selected field value has not appeared before."""
        deduped_records = []
        for record in records:
            value = record.get(self.field)
            if value not in self.seen:
                self.seen.add(value)
                deduped_records.append(record)
        return deduped_records

# Register the transform
transforms = {
    'dedupe': Dedupe
}