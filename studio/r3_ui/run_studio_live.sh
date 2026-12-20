#!/bin/sh
set -eu
d=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec /usr/bin/env -i PATH=/usr/bin:/bin LC_ALL=C PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 "$d/runtime/guard_offline.py" /usr/bin/python3 "$d/runtime/start_studio_session.py" "$@"
