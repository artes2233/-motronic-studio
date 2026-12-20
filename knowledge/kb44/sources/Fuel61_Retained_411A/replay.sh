#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
g++ -O3 -std=c++17 observe.cpp -o native
for name in fault control; do
  ./native cfaf.bin mask.bin "$name.events" 125000000 "$name.csv" > "$name.log"
done
python verify.py > verify.json
