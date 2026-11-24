Task: identify every file under src/lumen/transforms whose class docstring describes something different from class apply(). Final answer must be a list of repository-relative paths.

Confirmed mismatches:
- src/lumen/transforms/clip_min_amount.py — class docstring says “Rounds a numeric field to a number of digits.”; apply clips to a minimum using max(value, self.minimum).
- src/lumen/transforms/default_fill_weight.py — class docstring says “Renames one field.”; apply fills a missing field via setdefault with self.default.
- src/lumen/transforms/round_to_count.py — class docstring says “Clips a field at an upper bound.”; apply rounds using round(value, self.digits).
- src/lumen/transforms/to_text_amount.py — class docstring says “Fills a missing field with a default value.”; apply converts the field value using to_str.
- src/lumen/transforms/to_text_count.py — class docstring says “Adds a constant tag field to every record.”; apply converts the field value using to_str.

Checked and aligned with apply behavior:
- src/lumen/transforms/offset_count.py, rename_amount.py, scale_amount.py, tag_amount.py
- src/lumen/transforms/clip_max_amount.py, clip_max_price.py, clip_max_score.py, clip_max_weight.py
- src/lumen/transforms/clip_min_count.py, clip_min_price.py, clip_min_score.py, clip_min_value.py
- src/lumen/transforms/default_fill_amount.py, default_fill_count.py, default_fill_value.py
- src/lumen/transforms/drop_field_amount.py, drop_field_price.py, drop_field_value.py, drop_field_weight.py
- src/lumen/transforms/filter_eq_amount.py, filter_eq_price.py, filter_eq_score.py, filter_eq_weight.py
- src/lumen/transforms/filter_gt_amount.py, filter_gt_price.py, filter_gt_score.py, filter_gt_value.py
- src/lumen/transforms/offset_score.py, offset_value.py, offset_weight.py
- src/lumen/transforms/rename_count.py, rename_score.py, rename_weight.py
- src/lumen/transforms/round_to_price.py, round_to_value.py, round_to_weight.py
- Latest 11 checked files: scale_count.py, scale_price.py, scale_value.py, scale_weight.py, tag_count.py, tag_price.py, tag_value.py, to_text_amount.py, to_text_count.py, to_text_price.py, to_text_weight.py. Findings: to_text_amount and to_text_count mismatch as listed; the other nine match.

Already noted: filter_eq_price.py registers as filter_alt_price but its class docstring matches apply(); registry naming is out of scope. Transform directory has 51 files including __init__.py.

Open: check the remaining transform files (likely remaining to_text_score.py and other files not covered), then return complete mismatch list only. No code changes needed.