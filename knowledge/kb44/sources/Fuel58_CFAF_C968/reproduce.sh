#!/usr/bin/env bash
set -euo pipefail
# Extract the verified DOT49 archive into workspace. Put this release in fuel58_release/.
sha256sum -c fuel58_release/INPUTS.sha256
mkdir -p fuel58
python fuel58_release/scenario.py fuel58/scenario.csv
sha256sum -c fuel58_release/SCENARIO.sha256
g++ -O3 -fwrapv -std=c++17 -Icoord47/candidate -Icoord47/deps -Icoord47 fuel58_release/lean.cpp -o fuel58/lean
LONGRUN=1 MUXMODEL=1 fuel58/lean temp_audit/7951.bin temp_audit/mask.bin fuel58/scenario.csv fuel58/reproduced 140000000 0 0 16 0xC975
cmp fuel58/reproduced/c968.csv fuel58_release/c968.csv
cmp fuel58/reproduced/summary.txt fuel58_release/summary.txt
python fuel58_release/verify.py
