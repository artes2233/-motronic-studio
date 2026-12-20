#!/usr/bin/env bash
set -euo pipefail
D=agent_411a_6040
sha256sum -c "$D/INPUTS.sha256"
python "$D/make.py"
g++ -O2 -fwrapv -std=c++17 -Icoord47/candidate -Icoord47/deps -Icoord51 -Icoord47 "$D/wire.cpp" -o "$D/wire"
for k in b25 cfaf control; do
 rom=stock25/b25/7951.bin
 m=agent_411a_native/steady4800late.csv
 if [[ $k == cfaf ]]; then rom=temp_audit/7951.bin; fi
 if [[ $k == control ]]; then m=agent_411a_consume/control.csv; fi
 LONGRUN=1 MUXMODEL=1 "$D/wire" "$rom" temp_audit/mask.bin "$m" "$D/$k" 117000000 0 0 16 >"$D/$k.stdout" 2>&1
done
python "$D/verify.py"
python "$D/excerpts.py"
