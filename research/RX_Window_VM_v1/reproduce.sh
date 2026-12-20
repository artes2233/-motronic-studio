#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
python3 run.py "$1" "$2" >run.log
python3 long.py "$1" "$2"
python3 verify.py | tee verification.txt
