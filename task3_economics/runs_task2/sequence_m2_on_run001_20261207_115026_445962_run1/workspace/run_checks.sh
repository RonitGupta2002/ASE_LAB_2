#!/bin/sh
# Compatibility entry point for environments expecting the former check runner.
exec python scripts/verify.py "$@"
