#!/bin/bash
set -euo pipefail
D=agent_411a_native
sha256sum -c "$D/INPUTS.sha256"
sed 's/^0;ADC;3;444$/0;ADC;3;800/' agent_4114/long400.csv >"$D/adc3_800.csv"
python "$D/steady.py"
sed -e '/^1150000000;ADC;0;200$/d' -e 's/^1430000000;ADC;0;200$/1430000000;ADC;0;180/' "$D/steady4800.csv" >"$D/steady4800late.csv"
g++ -O2 -fwrapv -std=c++17 -Icoord47/candidate -Icoord47/deps -Icoord51 -Icoord47 "$D/passive.cpp" -o "$D/passive"
g++ -O2 -fwrapv -std=c++17 -Icoord47/candidate -Icoord47/deps "$D/zone.cpp" -o "$D/zone"
for v in b20 b25 cfaf; do
  rom="stock25/$v/7951.bin"; m=steady4800late; n=117000000
  if [[ $v == cfaf ]]; then rom=temp_audit/7951.bin; fi
  if [[ $v == b20 ]]; then m=steady4800; n=100000000; fi
  "$D/zone" "$rom" temp_audit/mask.bin >"$D/$v.zone.log"
  LONGRUN=1 MUXMODEL=1 "$D/passive" "$rom" temp_audit/mask.bin "$D/$m.csv" "$D/passive-$v" "$n" 0 0 16 >"$D/passive-$v.log" 2>&1
done
python "$D/pack.py"
python "$D/opcodes.py"
cp "$D/"*.zone.log "$D/evidence/"
python "$D/verify.py"
