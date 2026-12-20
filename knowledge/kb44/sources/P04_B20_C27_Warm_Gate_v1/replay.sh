#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
g++ -O2 -std=c++17 -fwrapv -I. native.cpp -o native
g++ -O2 -std=c++17 -fwrapv -I. warm_native.cpp -o warm_native
for k in control matched; do
  ./native b20.bin mask.bin "${k}_events.csv" 117000000 "${k}.csv" > "${k}.log"
done
./warm_native b20.bin mask.bin matched_events.csv 125000000 matched_extended.csv > matched_extended.log
python3 -S verify.py > verification.json
