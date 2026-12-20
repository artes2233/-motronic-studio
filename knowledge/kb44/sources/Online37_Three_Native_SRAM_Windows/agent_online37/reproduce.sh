#!/bin/sh
set -eu
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$(dirname "$0")/.."
sha256sum -c agent_online37/SHA256_INPUTS.txt
python agent_online37/scenario.py "$d/scenario.csv"
sha256sum "$d/scenario.csv"
g++ -O2 -fwrapv -std=c++17 -Icoord47/candidate -Icoord47/deps -Iagent_online37 -Icoord47 agent_online37/main.cpp -o "$d/test"
for variant in b20 b25 cfaf; do
  case "$variant" in cfaf) rom=temp_audit/7951.bin;; *) rom=stock25/"$variant"/7951.bin;; esac
  ("$d/test" "$rom" temp_audit/mask.bin "$d/scenario.csv" "$d/$variant" 100000000 0 0 16 > "$d/$variant.stdout" 2> "$d/$variant.session") &
  case "$variant" in b20) p1=$!;; b25) p2=$!;; cfaf) p3=$!;; esac
done
wait "$p1"; wait "$p2"; wait "$p3"
python agent_online37/verify.py "$d" > "$d/report.json"
cmp agent_online37/report.json "$d/report.json"
for variant in b20 b25 cfaf; do
  for f in lifecycle.csv summary.txt snapshot_read.csv client.csv native_read.csv observations.csv; do
    cmp "agent_online37/final/$variant/$f" "$d/$variant/$f"
  done
done
echo REPLAY_PASS
