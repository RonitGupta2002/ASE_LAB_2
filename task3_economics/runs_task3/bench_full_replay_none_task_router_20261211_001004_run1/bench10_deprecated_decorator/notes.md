The cause of the issue was related to the registration of transforms. The following corrections were applied:
1. Changed decorator from `@register("clip_alt_score")` to `@register("clip_max_score")` in `clip_max_score.py`.
2. Changed decorator from `@register("filter_alt_price")` to `@register("filter_eq_price")` in `filter_eq_price.py`.
3. Changed decorator from `@register("rename_alt_count")` to `@register("rename_count")` in `rename_count.py`.
4. Many of the transforms were not returning valid records due to incorrect handling of None values. Ensured that the apply methods properly manage None cases.