#!/bin/bash
set -euo pipefail
D=bh_uart_timing1645
g++ -O2 -fwrapv -std=c++17 -I"$D" -Icoord47/deps -Icoord47 "$D/main.cpp" -o "$D/vm"
env -u MUXMODEL -u CLIENT_GAP -u AFTER_ID -u NINTH_HIGH -u ABORT_LOW -u DISABLE_DTC_OBSERVER "$D/vm" stock25/b25/7951.bin temp_audit/mask.bin coord51/scenario_final.csv "$D/b25" 13000000 0 0 43 > "$D/b25.stdout" 2> "$D/b25.log"
python3 "$D/verify.py" "$D/b25"
