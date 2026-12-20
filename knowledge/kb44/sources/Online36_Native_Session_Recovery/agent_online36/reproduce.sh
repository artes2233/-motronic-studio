#!/bin/sh
set -eu
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$(dirname "$0")/.."
sha256sum -c agent_online36/SHA256_INPUTS.txt
g++ -O2 -fwrapv -std=c++17 -Icoord47/candidate -Icoord47/deps -Iagent_online36 -Icoord47 agent_online36/main.cpp -o "$d/test"
for variant in b20 b25 cfaf b20_high; do
  case "$variant" in
    cfaf) rom=temp_audit/7951.bin;;
    b25) rom=stock25/b25/7951.bin;;
    *) rom=stock25/b20/7951.bin;;
  esac
  case "$variant" in
    b20_high) scenario=scenario_high.csv; steps=1850000;;
    *) scenario=scenario_final.csv; steps=4400000;;
  esac
  GROUP_MODE=3 "$d/test" "$rom" temp_audit/mask.bin "agent_online36/$scenario" "$d/$variant" "$steps" 0 0 16 > "$d/$variant.stdout" 2> "$d/$variant.session"
  for f in lifecycle.csv summary.txt snapshot_read.csv client.csv wire.csv; do
    cmp "agent_online36/verified/$variant/$f" "$d/$variant/$f"
  done
done
python agent_online36/verify.py "$d" > "$d/verify.log"
cmp agent_online36/verify.log "$d/verify.log"
echo REPLAY_PASS
