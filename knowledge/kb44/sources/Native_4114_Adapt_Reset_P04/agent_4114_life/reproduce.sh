#!/usr/bin/env bash
set -euo pipefail
D=agent_4114_life
sha256sum -c "$D/INPUTS.sha256"
python "$D/make.py"
g++ -O2 -fwrapv -std=c++17 -Icoord47/candidate -Icoord47/deps -Icoord51 -Icoord47 "$D/trace.cpp" -o "$D/trace"
for k in b20 b25 cfaf control adc6; do
 rom=stock25/b20/7951.bin; m=agent_411a_native/adc3_800.csv; n=100000000
 case "$k" in
  b25) rom=stock25/b25/7951.bin;n=117000000;;
  cfaf) rom=temp_audit/7951.bin;n=117000000;;
  control) m=agent_4114/long400.csv;;
  adc6) m="$D/late_adc6.csv";;
 esac
 LONGRUN=1 MUXMODEL=1 GROUP_MODE=2 "$D/trace" "$rom" temp_audit/mask.bin "$m" "$D/$k" "$n" 0 0 16 >"$D/$k.stdout" 2>&1
done
python "$D/verify.py"
python "$D/reset_check.py"
