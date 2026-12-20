#!/bin/bash
set -euo pipefail
D=agent_load_semantics
sha256sum -c "$D/INPUTS.sha256"
python "$D/make.py"
g++ -O2 -fwrapv -std=c++17 -Icoord47/candidate -Icoord47/deps -Icoord47 "$D/trace.cpp" -o "$D/trace"
for k in b20 b25 cfaf; do
 r=stock25/$k/7951.bin
 if [[ $k == cfaf ]]; then r=temp_audit/7951.bin; fi
 GROUP_MODE=0 "$D/trace" "$r" temp_audit/mask.bin coord49/scenario.csv "$D/$k" 5000000 0 0 16 >"$D/$k.stdout" 2>&1
done
python "$D/verify.py"
