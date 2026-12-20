#!/bin/bash
set -euo pipefail
p=agent_cfaf_adc2_phase; base=agent_411a_native/steady4800late.csv
g++ -O2 -std=c++17 -fwrapv -Iagent_adc2_phase "$p/native.cpp" -o "$p/native"
for k in b25 cfaf; do (rom=stock25/b25/7951.bin; [[ $k != cfaf ]] || rom=temp_audit/7951.bin; "$p/native" "$rom" temp_audit/mask.bin <(awk -F';' '$1>=1540807700&&!a {print "1540807700;ADC;2;1000";a=1} $1>=1540960000&&!b {print "1540960000;ADC;2;333";b=1} {print}' "$base") 117000000 "$p/$k.trace.csv" > "$p/$k.log") & done
wait
python3 "$p/verify.py"
