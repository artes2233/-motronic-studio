#!/usr/bin/env bash
set -euo pipefail
if [[ -d agent_crank_scale ]];then cd agent_crank_scale;fi
python3 generate.py
sha256sum -c STIMULI.sha256
flags=(-O2 -fwrapv -std=c++17 -I../coord47/deps -I../coord51 -I../coord47)
g++ "${flags[@]}" native.cpp -o native
g++ "${flags[@]}" -I../coord47/candidate baseline.cpp -o baseline
for n in b20 b25 cfaf; do
 r=../stock25/$n/7951.bin
 if [[ $n == cfaf ]]; then r=../temp_audit/7951.bin; fi
 for k in constant variable varshift; do
  for x in v2 ref; do
   out=$x-$k-$n;exe=native;if [[ $x == ref ]];then exe=baseline;fi
   if [[ -d $out && ! -e $out/memory.bin ]]; then mv "$out" "$out.bundled"; fi
   if [[ ! -d $out ]]; then
    NO_DIAG=1 GROUP_MODE=2 ./$exe "$r" ../temp_audit/mask.bin "$k.csv" "$out" 8800000 0 0 16 > "$out.stdout" 2> "$out.log"
   fi
  done
 done
done
python3 verify.py
