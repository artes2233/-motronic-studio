#!/bin/sh
set -eu
if [ "$#" -ne 2 ]; then
  printf '%s\n' 'Использование: ./start.sh путь_к_7951.bin путь_к_mask.bin' >&2
  exit 2
fi
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec python3 -I -B "$here/serve.py" --rom "$1" --mask "$2"
