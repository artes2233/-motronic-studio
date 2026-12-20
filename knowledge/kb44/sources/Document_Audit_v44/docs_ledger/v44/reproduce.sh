#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
d=docs_ledger/v44
tmp=$(mktemp -d);trap 'rm -rf "$tmp"' EXIT
g++ -O2 -fwrapv -std=c++17 -Icoord47/candidate -Icoord47/deps "$d/vbat.cpp" -o "$tmp/test"
for m in b20 b25 cfaf; do
 case "$m" in cfaf) p=temp_audit/7951.bin;; *) p=stock25/"$m"/7951.bin;; esac
 "$tmp/test" "$p" temp_audit/mask.bin >"$d/$m.csv" 2>"$d/$m.log"
done
sha256sum stock25/{b20,b25}/7951.bin temp_audit/{7951,mask}.bin coord47/candidate/core58.inc coord47/deps/board.inc "$d"/{f2beda12,dfb0b6f5}.md rp_adapter.rar docs_ledger/v43/ledger.json diolum_dme31/{DME31.prg,DME31_R.prg,DIOLUM_DME31_DME31_R_original_files.zip} >"$d/SHA256_INPUTS.txt"
