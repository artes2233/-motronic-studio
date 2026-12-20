#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
d=docs_ledger/v39
tmp=$(mktemp -d);trap 'rm -rf "$tmp"' EXIT
g++ -O2 -fwrapv -std=c++17 -Icoord47/candidate -Icoord47/deps "$d/adc_diag.cpp" -o "$tmp/test"
for m in b20 b25 cfaf;do
 case $m in cfaf) p=temp_audit/7951.bin;; *) p=stock25/$m/7951.bin;; esac
 "$tmp/test" "$p" temp_audit/mask.bin | gzip -n >"$d/$m.csv.gz"
done
sha256sum stock25/{b20,b25}/7951.bin temp_audit/{7951,mask}.bin coord47/candidate/core58.inc coord47/deps/board.inc "$d"/{5d616d1a,f39363f1}.md rp_adapter.rar K7951.rar docs_ledger/v38/ledger.json >"$d/SHA256_INPUTS.txt"
