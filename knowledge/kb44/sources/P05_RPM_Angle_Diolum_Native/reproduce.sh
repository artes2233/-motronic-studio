#!/usr/bin/env bash
set -euo pipefail
if [[ -d agent_rpm_scale ]]; then cd agent_rpm_scale; fi
npm install --no-audit --no-fund --ignore-scripts
node dis.cjs
python3 gen.py
sha256sum -c STIMULUS.sha256
flags=(-O2 -fwrapv -std=c++17 -I../coord47/candidate -I../coord47/deps -I../coord47)
g++ "${flags[@]}" main.cpp -o native
g++ "${flags[@]}" baseline.cpp -o baseline
for n in b20 b25 cfaf; do
 r=../stock25/$n/7951.bin; [[ $n != cfaf ]] || r=../temp_audit/7951.bin
 for m in run ref;do
  exe=native; [[ $m != ref ]] || exe=baseline
  out="$m-$n"
  if [[ -d "$out" && ! -e "$out/memory.bin" ]]; then mv "$out" "$out.bundled";fi
  if [[ ! -d "$out" ]]; then
   ./$exe "$r" ../temp_audit/mask.bin scenario.csv "$out" 5500000 0 0 16 > "$out.stdout" 2> "$out.log"
  fi
 done
done
python3 verify.py
