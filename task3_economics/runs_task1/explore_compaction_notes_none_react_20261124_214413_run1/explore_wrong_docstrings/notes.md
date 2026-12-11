Task: identify src/lumen/transforms files whose class docstring describes a different action from apply(); submit paths only as list of strings.

Confirmed mismatches:
- src/lumen/transforms/clip_min_amount.py — ClipMinAmount docstring says rounds numeric field to digits; apply() uses max(value, self.minimum), clipping lower bound.
- src/lumen/transforms/default_fill_weight.py — docstring says renames one field; apply() fills missing field via setdefault(self.field, self.default).
- src/lumen/transforms/round_to_count.py — docstring says clips at upper bound; apply() rounds using round(value, self.digits).
- src/lumen/transforms/to_text_amount.py — docstring says fills missing field with default; apply() converts field via to_str.
- src/lumen/transforms/to_text_count.py — docstring says adds constant tag field; apply() converts field via to_str.

Checked consistent: round_to_price.py, round_to_value.py, round_to_weight.py (docstrings/action both rounding); to_text_price.py and to_text_weight.py (docstring converts one field to text; apply uses to_str).

Directory inventory: 50 transform modules plus __init__.py. Search class/docstring/apply excerpts truncated at 84/200 matches; all still-open modules need auditing. Existing search shows many ordinary descriptions but not apply bodies. No files changed.

Open: verify rest of modules, particularly those not covered and suspicious docs. Current confirmed final list has 5 paths; be alert for more.