#!/usr/bin/env bash
set -euo pipefail
D=agent_s750_boundary
sha256sum -c "$D/INPUTS.sha256"
python "$D/make.py"
g++ -O2 -fwrapv -std=c++17 -Icoord47/deps -Icoord47 "$D/native.cpp" -o "$D/native"
g++ -O2 -fwrapv -std=c++17 -Icoord47/candidate -Icoord47/deps "$D/strobe.cpp" -o "$D/strobe"
g++ -O2 -fwrapv -std=c++17 -Icoord47/candidate -Icoord47/deps "$D/service.cpp" -o "$D/service"
for k in b20 b25 cfaf;do
 r=stock25/$k/7951.bin
 if [[ $k == cfaf ]]; then r=temp_audit/7951.bin; fi
 GROUP_MODE=0 "$D/native" "$r" temp_audit/mask.bin coord49/scenario.csv "$D/$k" 5000000 0 0 16 >"$D/$k.stdout" 2>&1
 "$D/strobe" "$r" temp_audit/mask.bin >"$D/$k.final.csv"
 "$D/service" "$r" temp_audit/mask.bin >"$D/$k.service.csv"
done
python "$D/verify.py"
