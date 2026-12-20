#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
d=docs_ledger/v33
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
g++ -std=c++17 -O2 -Icoord47/candidate -Icoord47/deps "$d/dwell.cpp" -o "$tmp/dwell"
for n in b20 b25 cfaf; do
 case $n in cfaf) p=temp_audit/7951.bin;; *) p=stock25/$n/7951.bin;; esac
 "$tmp/dwell" "$p" temp_audit/mask.bin >"$tmp/$n.csv" 2>"$d/$n.log"
 awk -F, 'NR==1||$1=="native"' "$tmp/$n.csv" >"$d/$n.map_nodes.csv"
 sha256sum "$tmp/$n.csv" | cut -d' ' -f1 >"$d/$n.full_csv.sha256"
done
sha256sum stock25/{b20,b25}/7951.bin temp_audit/{7951,mask}.bin coord47/candidate/core58.inc coord47/deps/board.inc "$d"/{17ad7425,885299cc,5a832cce}.md K7951.rar rp_adapter.rar docs_ledger/v32/ledger.json >"$d/SHA256_INPUTS.txt"
