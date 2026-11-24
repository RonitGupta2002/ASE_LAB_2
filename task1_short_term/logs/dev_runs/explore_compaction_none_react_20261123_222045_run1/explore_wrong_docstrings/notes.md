AUTO-NOTES from compaction at step 5
STATE:
- `src/lumen/transforms` contains 51 files. Its directory listing was fully checked, but no file contents were successfully read.
- A `search_code` search for `class |def apply` in `src/lumen/transforms/*.py` returned matches, but the output was truncated at `filter_gt_price.py`; it did not establish which docstrings differ from their `apply()` methods.
- The listed transform files are: `src/lumen/transforms/__init__.py`, `clip_max_amount.py`, `clip_max_price.py`, `clip_max_score.py`, `clip_max_weight.py`, `clip_min_amount.py`, `clip_min_count.py`, `clip_min_price.py`, `clip_min_score.py`, `clip_min_value.py`, `default_fill_amount.py`, `default_fill_count.py`, `default_fill_value.py`, `default_fill_weight.py`, `drop_field_amount.py`, `drop_field_price.py`, `drop_field_value.py`, `drop_field_weight.py`, `filter_eq_amount.py`, `filter_eq_price.py`, `filter_eq_score.py`, `filter_eq_weight.py`, `filter_gt_amount.py`, `filter_gt_price.py`, `filter_gt_score.py`, `filter_gt_value.py`, `offset_count.py`, `offset_score.py`, `offset_value.py`, `offset_weight.py`, `rename_amount.py`, `rename_count.py`, `rename_score.py`, `rename_weight.py`, `round_to_count.py`, `round_to_price.py`, `round_to_value.py`, `round_to_weight.py`, `scale_amount.py`, `scale_count.py`, `scale_price.py`, `scale_value.py`, `scale_weight.py`, `tag_amount.py`, `tag_count.py`, `tag_price.py`, `tag_value.py`, `to_text_amount.py`, `to_text_count.py`, `to_text_price.py`, `to_text_weight.py` (all under `src/lumen/transforms/`).
- No mismatches have been identified yet.

NEXT STEPS:
1. Read the class docstring and `apply()` implementation for every transform file.
2. Compare described behavior with actual behavior; collect only mismatching files.
3. Return their repository-relative paths as a list of strings.

LEARNINGS:
- The transform modules expose classes inheriting `Stage` with `apply(self, records: list[dict]) -> list[dict]`.
- A `python -c` command attempting to print all files failed with “no shell features allowed; give one plain command.” Don’t repeat that command; use repository file-reading/search tools to inspect contents.