#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
g++ -O2 -std=c++17 -fwrapv -I. observe.cpp -o observe
for variant in B20 B25 CFAF; do
  for case in control temperature; do
    mkdir -p "$variant/$case"
    ./observe "$variant.bin" mask.bin scenario.csv "$variant/$case" 48000000 < "$case.commands.txt" > "$variant/$case/receipts.jsonl" 2> "$variant/$case/worker.log"
  done
done
python3 -S verify_new.py > verification.json
