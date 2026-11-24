AUTO-NOTES from compaction at step 11
STATE:
- Registration search across `src/**/*.py` found 51 names: `clip_max_amount`, `clip_max_price`, `clip_alt_score`, `clip_max_weight`, `clip_min_amount`, `clip_min_count`, `clip_min_price`, `clip_min_score`, `clip_min_value`, `default_fill_amount`, `default_alt_count`, `default_alt_value`, `default_fill_weight`, `drop_field_amount`, `drop_field_price`, `drop_field_value`, `drop_field_weight`, `filter_eq_amount`, `filter_alt_price`, `filter_eq_score`, `filter_eq_weight`, `filter_gt_amount`, `filter_gt_price`, `filter_gt_score`, `filter_gt_value`, `offset_count`, `offset_score`, `offset_value`, `offset_weight`, `rename_amount`, `rename_alt_count`, `rename_score`, `rename_weight`, `round_to_count`, `round_to_price`, `round_to_value`, `round_to_weight`, `scale_amount`, `scale_count`, `scale_price`, `scale_value`, `scale_alt_weight`, `tag_amount`, `tag_count`, `tag_price`, `tag_value`, `to_text_amount`, `to_text_count`, `to_text_price`, `to_text_weight`.
- `tests/integration/test_pipeline_end_to_end.py` and `tests/unit/test_pipeline.py` were fully checked. Integration only imports `lumen.transforms` to register stages; do not count that as individual stage use. Pipeline tests instantiate only local `Doubler`.
- Test inventory lists 49 Python files. Search results visibly confirm lookups for `clip_max_amount`, `clip_max_price`, `clip_alt_score`, `clip_max_weight`, `clip_min_count`, `clip_min_price`, `clip_min_score`, `clip_min_value`, `default_fill_amount`, `default_alt_value`, and the three visible `drop_field_*` names. The broad test search output and `get_stage|lumen.transforms.|Stage\(` output were truncated, so the remaining names are not yet established.

NEXT STEPS:
1. Check all `tests/**/*.py` for explicit stage imports, instantiations, and `get_stage("...")` lookups; exclude blanket `import lumen.transforms`.
2. Compare used registry names against the 51-name list above, accounting for aliases such as `clip_alt_score` in `tests/unit/test_clip_max_score.py` and `default_alt_value` in `tests/unit/test_default_fill_value.py`.
3. Return only unused registered names as a list of strings.

LEARNINGS:
- Compare decorator registry names, not class names or test filenames; e.g. `clip_max_score.py` registers `clip_alt_score`.
- The truncated search results cannot establish the final answer.