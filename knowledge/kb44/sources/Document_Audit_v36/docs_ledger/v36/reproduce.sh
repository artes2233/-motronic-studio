#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
d=docs_ledger/v36
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
g++ -O2 -fwrapv -std=c++17 -Icoord47/candidate -Icoord47/deps "$d/scan.cpp" -o "$tmp/scan"
for n in b20 b25 cfaf; do
 case $n in cfaf) p=temp_audit/7951.bin;; *) p=stock25/$n/7951.bin;; esac
 "$tmp/scan" "$p" temp_audit/mask.bin 2>"$d/$n.log" | gzip -n >"$d/$n.csv.gz"
done
sha256sum stock25/{b20,b25}/7951.bin temp_audit/{7951,mask}.bin coord47/candidate/core58.inc coord47/deps/board.inc "$d"/{73fd4039,c167f7d0}.md rp_adapter.rar docs_ledger/v35/ledger.json >"$d/SHA256_INPUTS.txt"
