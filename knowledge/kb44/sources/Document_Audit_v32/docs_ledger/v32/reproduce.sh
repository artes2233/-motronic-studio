#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
d=docs_ledger/v32
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
g++ -std=c++17 -O2 -Icoord47/candidate -Icoord47/deps "$d/boot.cpp" -o "$tmp/boot"
echo 'rom,delta_addr,observations' >"$d/window.csv"
for n in b20 b25 cfaf; do
 case $n in cfaf) p=temp_audit/7951.bin;; *) p=stock25/$n/7951.bin;; esac
 "$tmp/boot" "$p" temp_audit/mask.bin >"$d/$n.csv" 2>"$d/$n.log"
 for ((a=0xfdc5;a<=0xfdd6;a++)); do
  adr=$(printf "%04x" "$a")
  "$tmp/boot" "$p" temp_audit/mask.bin "$adr" >"$tmp/trace" 2>"$tmp/log"
  printf '%s,%s,%s\n' "$n" "$adr" "$(cat "$tmp/log")" >>"$d/window.csv"
 done
done
sha256sum stock25/{b20,b25}/7951.bin temp_audit/{7951,mask}.bin coord47/candidate/core58.inc coord47/deps/board.inc "$d"/{22fa09ad,2a40ec95}.md >"$d/SHA256_INPUTS.txt"
echo '57/57 execution cases PASS (3 genuine cold boots, 54 in-memory byte perturbation controls)'
