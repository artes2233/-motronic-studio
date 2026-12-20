#!/usr/bin/env bash
set -euo pipefail
D=agent_c968
sha256sum -c "$D/INPUTS.sha256"
python "$D/make.py"
python "$D/extend.py"
python "$D/scenarios.py"
g++ -O2 -fwrapv -std=c++17 -Icoord47/candidate -Icoord47/deps -Icoord51 -Icoord47 "$D/native.cpp" -o "$D/native"
for row in 'sweep b20 6800000' 'load-sweep b25 2500000' 'c968-b20 b20 100000000' 'c968-b25 b25 119000000' 'extend-b25 b25 152000000' 'admitted-b20 b20 100000000' 'admitted-b25 b25 152000000'; do
 set -- $row
 a=$1
 if [[ $1 == extend-b25 ]]; then a=extended; fi
 LONGRUN=1 MUXMODEL=1 "$D/native" "stock25/$2/7951.bin" temp_audit/mask.bin "$D/$a.csv" "$D/$1" "$3" 0 0 16 >"$D/$1.log" 2>&1
done
python "$D/check.py"
