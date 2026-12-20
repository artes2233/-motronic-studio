#!/usr/bin/env bash
set -euo pipefail
if [[ -d agent_phase_loss ]]; then cd agent_phase_loss; fi
python3 gen.py
flags=(-O2 -fwrapv -std=c++17 -I../coord47/candidate -I../coord47/deps -I../coord51 -I../coord47)
g++ "${flags[@]}" native.cpp -o native
g++ "${flags[@]}" ../coord51/main.cpp -o baseline
for n in b20 b25 cfaf; do
 r=../stock25/$n/7951.bin
 if [[ $n == cfaf ]]; then r=../temp_audit/7951.bin; fi
 for k in loss good early; do
  for x in v2 ref; do
   exe=native; if [[ $x == ref ]]; then exe=baseline; fi
   out=$x-$k-$n
   if [[ -d $out && ! -e $out/full-run.marker && ! -e $out/memory.bin ]]; then mv "$out" "$out.bundled"; fi
   if [[ ! -d $out ]]; then
    GROUP_MODE=2 ./$exe "$r" ../temp_audit/mask.bin "$k.csv" "$out" 9000000 0 0 16 > "$out.stdout" 2> "$out.log"
   fi
  done
 done
done
python3 verify.py
