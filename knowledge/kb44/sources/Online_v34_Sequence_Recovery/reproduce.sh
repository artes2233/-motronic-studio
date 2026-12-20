#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
g++ -O2 -std=c++17 -Wall -Wextra replay.cpp -o /tmp/motronic_v34_replay
/tmp/motronic_v34_replay inputs/b20.csv inputs/b25.csv inputs/cfaf.csv > /tmp/motronic_v34_native.log 2>/tmp/motronic_v34_trace.log
cmp native_replay.log /tmp/motronic_v34_native.log
python3 test_guard.py >/tmp/motronic_v34_guard.json
cmp guard_test.json /tmp/motronic_v34_guard.json
printf 'Reproduction PASS\n'
