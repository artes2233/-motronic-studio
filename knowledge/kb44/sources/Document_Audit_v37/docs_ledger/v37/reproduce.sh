#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
d=docs_ledger/v37
tmp=$(mktemp -d);trap 'rm -rf "$tmp"' EXIT
g++ -O2 -fwrapv -std=c++17 -Icoord47/candidate -Icoord47/deps "$d/wake.cpp" -o "$tmp/wake"
for n in b20 b25 cfaf; do
case $n in cfaf) p=temp_audit/7951.bin;; *) p=stock25/$n/7951.bin;; esac
"$tmp/wake" "$p" temp_audit/mask.bin >"$d/$n.csv"
done
sha256sum stock25/{b20,b25}/7951.bin temp_audit/{7951,mask}.bin coord47/candidate/core58.inc coord47/deps/board.inc "$d"/{51b07861,d993ad41,95b87b6e}.md rp_adapter.rar K7951.rar docs_ledger/v36/ledger.json >"$d/SHA256_INPUTS.txt"
