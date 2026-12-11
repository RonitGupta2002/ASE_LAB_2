AUTO-NOTES from compaction at step 14
STATE:
- Confirmed mismatches:
  - `src/lumen/transforms/clip_min_amount.py` — class docstring describes rounding; `apply()` clips to a minimum.
  - `src/lumen/transforms/default_fill_weight.py` — describes renaming; `apply()` fills a missing field with a default.
  - `src/lumen/transforms/round_to_count.py` — describes upper-bound clipping; `apply()` rounds.
  - `src/lumen/transforms/to_text_amount.py` — describes default filling; `apply()` converts a field to text.
  - `src/lumen/transforms/to_text_count.py` — describes adding a constant tag; `apply()` converts a field to text.
- Also checked with no mismatch: `clip_max_amount.py`, `clip_max_price.py`, `clip_max_score.py`, `clip_max_weight.py`, `clip_min_count.py`, `clip_min_price.py`, `clip_min_score.py`, `clip_min_value.py`, `default_fill_amount.py`, `default_fill_count.py`, `default_fill_value.py`, `drop_field_amount.py`, `drop_field_price.py`, `drop_field_value.py`, `drop_field_weight.py`, `filter_eq_amount.py`, `filter_eq_price.py`, `filter_eq_score.py`, `filter_eq_weight.py`, `filter_gt_amount.py`, `filter_gt_price.py`, `filter_gt_score.py`, `filter_gt_value.py`, `offset_count.py`, `offset_score.py`, `offset_value.py`, `offset_weight.py`, `rename_amount.py`, `rename_count.py`, `rename_score.py`, `rename_weight.py`, `round_to_price.py`, `round_to_value.py`, `round_to_weight.py`, `scale_amount.py`.
- 40 of 51 entries in `src/lumen/transforms/` have been checked.

NEXT STEPS:
1. Compare the class docstring and `apply()` behavior in the remaining 11 files: `scale_count.py`, `scale_price.py`, `scale_value.py`, `scale_weight.py`, `tag_amount.py`, `tag_count.py`, `tag_price.py`, `tag_value.py`, `to_text_price.py`, `to_text_weight.py`, and `__init__.py`.
2. Return all confirmed mismatch paths as a list of strings, including the five already confirmed.

LEARNINGS:
- Verify mismatches by comparing each class docstring directly with its `apply()` implementation; search results alone are insufficient.
- `filter_eq_price.py` registers as `"filter_alt_price"`, but its class docstring and `apply()` agree, so it is not a mismatch.