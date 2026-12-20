#!/bin/sh
set -eu
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cd "$(dirname "$0")/.."
sha256sum -c agent_online38/SHA256_INPUTS.txt
python agent_online37/scenario.py "$d/scenario.csv"
echo '8a2f6bd0ced6591bd75008544a2c315dd0d85f03ef13d419f104c47bd5b55732  '"$d/scenario.csv" | sha256sum -c -
g++ -O2 -fwrapv -std=c++17 -Icoord47/candidate -Icoord47/deps -Iagent_online38 -Icoord47 agent_online38/main.cpp -o "$d/test"
for variant in b20 b25 cfaf; do
 case "$variant" in cfaf) rom=temp_audit/7951.bin;; *) rom=stock25/"$variant"/7951.bin;; esac
 ("$d/test" "$rom" temp_audit/mask.bin "$d/scenario.csv" "$d/$variant" 100000000 0 0 16 > "$d/$variant.stdout" 2> "$d/$variant.session") &
 case "$variant" in b20) p1=$!;; b25) p2=$!;; cfaf) p3=$!;; esac
done
wait "$p1"; wait "$p2"; wait "$p3"
python agent_online38/verify.py "$d" > "$d/report.json"
cmp agent_online38/report.json "$d/report.json"
for variant in b20 b25 cfaf; do
 for f in lifecycle.csv summary.txt snapshot_read.csv snapshot_issue.csv native_read.csv qualified_cells.csv memory.bin; do
  cmp "agent_online38/run/$variant/$f" "$d/$variant/$f"
 done
done
echo REPLAY_PASS
