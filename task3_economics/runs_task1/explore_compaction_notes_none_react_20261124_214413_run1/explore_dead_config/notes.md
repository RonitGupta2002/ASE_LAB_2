Task: answer which [lumen] keys defined in project.toml are never read by code in src/, tools/, tests/. Required format list of dotted names.

Exact defined keys and values from initial full read of project.toml:
- pipeline.batch_size=500
- pipeline.fail_fast=true
- pipeline.default_stages=["scale_value","clip_min_score"]
- io.csv_delimiter=";"
- io.encoding="utf-8"
- io.null_marker="NULL"
- lint.forbid_print=true
- lint.require_docstrings=true
- lint.max_line_length=120
- validation.strict=false
- validation.max_errors=25
- legacy.coerce_enabled=false
- reporting.format="table"
- reporting.destination="stdout"
- telemetry.endpoint="https://telemetry.example.invalid/ingest"

Files/directories examined:
- project.toml was fully read previously (current conversation summary preserves exact table keys/values).
- src/lumen/core/config.py fully read: config loader loads [lumen] dictionary; Config.get traverses dotted key; no implicit key accesses beyond generic traversal.
- Tools search exact all candidate keys: actual reads found in src/lumen/core/pipeline.py (pipeline.default_stages, pipeline.fail_fast, pipeline.batch_size), src/lumen/io_/csv_source.py (io.csv_delimiter, io.encoding), src/lumen/io_/json_source.py (io.encoding), src/lumen/validation/rules.py (validation.max_errors, validation.strict), tools/lint.py (lint.forbid_print, lint.require_docstrings, lint.max_line_length). tests/unit/test_config.py reads pipeline.batch_size; generic get also tests absent key.
- tools/lint.py read fully; confirms only three lint keys reads.
- Search across *.py for `get_config|Config\(|config\[|config\.get|_config|tomllib` returns only generic loader plus listed explicit reads. No evidence of dynamic [lumen] key reads.
- Search exact candidate names confirmed only these read keys (also docs/comments). No hidden pathways in results.

Therefore likely keys never read (complete defined list minus 10 read): io.null_marker, legacy.coerce_enabled, reporting.format, reporting.destination, telemetry.endpoint. No files changed. Still open: final submit with these dotted strings.