#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
d=docs_ledger/v34
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
g++ -O2 -std=c++17 -Icoord47/candidate -Icoord47/deps "$d/deadtime.cpp" -o "$tmp/deadtime"
for n in b20 b25 cfaf; do
 case $n in cfaf) p=temp_audit/7951.bin;; *) p=stock25/$n/7951.bin;; esac
 "$tmp/deadtime" "$p" temp_audit/mask.bin >"$d/$n.csv" 2>"$d/$n.log"
done
sha256sum stock25/{b20,b25}/7951.bin temp_audit/{7951,mask}.bin coord47/candidate/core58.inc coord47/deps/board.inc "$d"/{37000f40,8849f542,05b1d78c}.md K7951.rar rp_adapter.rar docs_ledger/v33/ledger.json >"$d/SHA256_INPUTS.txt"
