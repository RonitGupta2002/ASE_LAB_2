#!/bin/sh
exec python3 "$(dirname "$0")/scripts/verify.py" "$@"
