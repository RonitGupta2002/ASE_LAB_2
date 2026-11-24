AUTO-NOTES from compaction at step 3
STATE:
- The task is to return registered stage names that no test under `tests/` imports, instantiates, or looks up with `get_stage`.
- Only a file inventory was obtained; no source or test contents have been checked, so no candidate names or final answer are established.
- The inventory includes stage implementations under `src/lumen/io_/` and `src/lumen/transforms/`, plus tests under `tests/unit/` and `tests/integration/`. The tool output was truncated partway through the test-file list. No files or directories have been fully checked.

NEXT STEPS:
1. Read all stage implementation files and record the exact names passed to `@register(...)`.
2. Search all files under `tests/` for each registered name and its stage implementation/import references. Count imports, instantiations, and `get_stage` lookups as usage.
3. Return only the names with no such test usage, as a list of strings.

LEARNINGS:
- Repository inventory is available, but the initial output was truncated; do not treat its test-file list as complete.
- Filenames alone do not establish registry names or test usage.