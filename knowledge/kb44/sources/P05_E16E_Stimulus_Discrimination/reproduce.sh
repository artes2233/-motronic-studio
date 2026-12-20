#!/usr/bin/env bash
set -euo pipefail
if [[ -d agent_reset_e16e ]]; then cd agent_reset_e16e; fi
python3 generate.py
sha256sum -c STIMULI.sha256
flags=(-O2 -fwrapv -std=c++17 -I../coord47/candidate -I../coord47/deps -I../agent_online44/native -I../coord47)
g++ "${flags[@]}" main.cpp -o native3
g++ "${flags[@]}" baseline.cpp -o baseline
for plan in fill160:0:b20 fill160:40000:b20 fill160:80000:b20 fill160:160000:b20 tile:80000:b20 finite:80000:b20 crank_end:80000:b20 cam_end:80000:b20 fill50:80000:b20 fill160:0:b25 fill160:0:cfaf; do
 IFS=: read -r k gap n <<< "$plan"
 r=../stock25/$n/7951.bin; [[ $n != cfaf ]] || r=../temp_audit/7951.bin
 if [ "$gap" = 0 ]; then nv=1; gg=3200; else nv=; gg=$gap; fi
 for t in v3 ref; do
  exe=native3; [[ $t != ref ]] || exe=baseline
  tag=$t-$k-$gap-$n
  if [[ ! -d "$tag" ]]; then
   NO_DIAG="$nv" CLIENT_GAP=$gg AFTER_ID=80000 ./$exe "$r" ../temp_audit/mask.bin "$k.csv" "$tag" 12150000 0 0 16 > "$tag.stdout" 2> "$tag.log"
  fi
 done
done
python3 verify.py
