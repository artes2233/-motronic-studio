#!/bin/bash
set -euo pipefail
p=agent_b25_fault_frame; base=agent_411a_native/steady4800late.csv
test "$(sha256sum "$base" | cut -d' ' -f1)" = 260d598c76baee4a84d53fa7897d0c3546cb818acd26062a43849adde2dd3582
g++ -O2 -std=c++17 -fwrapv -Iagent_adc2_phase "$p/native.cpp" -o "$p/native"
"$p/native" stock25/b25/7951.bin temp_audit/mask.bin "$base" 117000000 "$p/control.csv" > "$p/control.log" &
p1=$!
"$p/native" stock25/b25/7951.bin temp_audit/mask.bin <(awk -F';' '$1>=1540887700&&!a {print "1540887700;ADC;2;1000";a=1} $1>=1540960000&&!b {print "1540960000;ADC;2;333";b=1} {print}' "$base") 117000000 "$p/target.csv" > "$p/target.log" &
p2=$!
wait "$p1"; wait "$p2"
python "$p/verify.py" > "$p/verify.json"
