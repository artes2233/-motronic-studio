#!/bin/bash
set -euo pipefail
d=fuel58_controls
python "$d/scenario.py" "$d/positive.csv"
test "$(sha256sum "$d/positive.csv"|cut -d' ' -f1)" = 91b4ef3eef17fba36c9e801bf9c415c7c83c95768ab4df8caa2ca815809aa221
g++ -O3 -fwrapv -std=c++17 -Icoord47/candidate -Icoord47/deps -Icoord47 "$d/lean.cpp" -o "$d/lean"
mkdir -p "$d"/{hold650,late-break}
LONGRUN=1 MUXMODEL=1 "$d/lean" temp_audit/7951.bin temp_audit/mask.bin <(sed '/^1540000000;ADC;6;400$/d' "$d/positive.csv") "$d/hold650" 140000000 0 0 16 0xC975 >"$d/hold650.log" 2>&1 &
p1=$!
LONGRUN=1 MUXMODEL=1 "$d/lean" temp_audit/7951.bin temp_audit/mask.bin <(awk -F';' '$1>=1832120000&&!a{print "1832120000;ADC;6;512";a=1} $1>=1832470000&&!b{print "1832470000;ADC;6;400";b=1} {print}' "$d/positive.csv") "$d/late-break" 140000000 0 0 16 0xC975 >"$d/late-break.log" 2>&1 &
p2=$!
wait "$p1"
wait "$p2"
python "$d/verify.py"
