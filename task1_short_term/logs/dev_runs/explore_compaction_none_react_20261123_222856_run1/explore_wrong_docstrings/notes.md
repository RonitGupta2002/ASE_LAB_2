AUTO-NOTES from compaction at step 8
STATE:
- Confirmed class-docstring/`apply()` mismatches:
  - `src/lumen/transforms/clip_min_amount.py` — docstring says it rounds a numeric field; `apply()` enforces a lower bound with `max(value, self.minimum)`.
  - `src/lumen/transforms/default_fill_weight.py` — docstring says it renames a field; `apply()` fills a missing field using `copy.setdefault(self.field, self.default)`.
  - `src/lumen/transforms/round_to_count.py` — docstring says it clips a field at an upper bound; `apply()` rounds the field using `round(value, self.digits)`.
- Fully checked and matched: `src/lumen/transforms/clip_max_amount.py`, `clip_max_price.py`, `clip_max_score.py`, `clip_max_weight.py`, `clip_min_count.py`, `clip_min_price.py`, `clip_min_score.py`, `clip_min_value.py`, `default_fill_amount.py`, `default_fill_count.py`, `default_fill_value.py`, `drop_field_amount.py`, `drop_field_price.py`, `drop_field_value.py`, `drop_field_weight.py`, `filter_eq_amount.py`, `filter_eq_price.py`, `filter_eq_score.py`, `filter_eq_weight.py`, `filter_gt_amount.py`, `filter_gt_price.py`, `filter_gt_score.py`, `filter_gt_value.py`, `offset_count.py`, `offset_score.py`, `offset_value.py`, `offset_weight.py`, `rename_amount.py`, `rename_count.py`, `rename_score.py`, `rename_weight.py`, `round_to_price.py`, `round_to_value.py`, `round_to_weight.py`, `scale_amount.py`, `scale_count.py`, and `scale_price.py` (all under `src/lumen/transforms/`).

NEXT STEPS:
1. Check `src/lumen/transforms/__init__.py`, `scale_value.py`, `scale_weight.py`, `tag_amount.py`, `tag_count.py`, `tag_price.py`, `tag_value.py`, `to_text_amount.py`, `to_text_count.py`, `to_text_price.py`, and `to_text_weight.py`.
2. Compare each class docstring with its `apply()` behavior; include any further mismatches in the final list.

LEARNINGS:
- Compare the documented transform behavior directly with what `apply()` does.
- Flattening records alone is not a mismatch if the documented transform still occurs.