#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python prepare.py "$1"
sha256sum -c INPUTS.sha256
g++ -O2 -std=c++17 native.cpp -o native
for r in b20 b25 cfaf; do
 for s in control sweep; do
  ./native inputs/$r.bin inputs/mask.bin $s.csv 7000000 $r-$s.trace.csv > $r-$s.log
 done
done
python verify.py
