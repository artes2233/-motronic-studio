#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
d=docs_ledger/v35
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
g++ -O2 -fwrapv -std=c++17 -Icoord47/candidate -Icoord47/deps "$d/adc0.cpp" -o "$tmp/adc0"
for n in b20 b25 cfaf; do
 case $n in cfaf) p=temp_audit/7951.bin;; *) p=stock25/$n/7951.bin;; esac
 "$tmp/adc0" "$p" temp_audit/mask.bin >"$d/$n.csv" 2>"$d/$n.log"
done
sha256sum stock25/{b20,b25}/7951.bin temp_audit/{7951,mask}.bin coord47/candidate/core58.inc coord47/deps/board.inc "$d"/{66ee390e,95be2eea,d6dff5f4}.md K7951.rar rp_adapter.rar docs_ledger/v34/ledger.json >"$d/SHA256_INPUTS.txt"
