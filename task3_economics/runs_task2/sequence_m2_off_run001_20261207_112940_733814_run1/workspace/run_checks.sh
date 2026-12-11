#!/bin/sh
exec python "$(dirname "$0")/scripts/verify.py" "$@"
