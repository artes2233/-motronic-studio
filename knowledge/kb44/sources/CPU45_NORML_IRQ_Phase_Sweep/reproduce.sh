#!/usr/bin/env bash
set -euo pipefail
g++ -O2 -fwrapv -std=c++17 irq_phase.cpp -o base
g++ -O2 -fwrapv -std=c++17 -DPATCH_N_ONLY irq_phase.cpp -o n_only
for rom in b20 b25 cfaf; do
 for variant in base n_only; do
  ./$variant "$rom.bin" mask.bin > "${rom}_${variant}.csv" 2> "${rom}_${variant}.stderr"
 done
done
python3 compare_phase.py | tee comparison.log
sha256sum -c OUTPUT_SHA256.txt
