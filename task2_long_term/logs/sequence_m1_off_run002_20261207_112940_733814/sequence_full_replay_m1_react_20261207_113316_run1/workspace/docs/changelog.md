# Changelog

## Unreleased

Removed the deprecated record-flattening helper from the `clip_alt_score` transform; flat records retain the same clipping behavior.

## 2026-11-xx: check runner replaced

`run_checks.sh` is gone. Run `python scripts/verify.py` instead; it works on every platform.
