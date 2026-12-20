#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
d=docs_ledger/cmd01_correlation
tmp=$(mktemp -d);trap 'rm -rf "$tmp"' EXIT
g++ -O2 -fwrapv -std=c++17 -Icoord47/candidate -Icoord47/deps -I"$d" -Icoord47 "$d/main.cpp" -o "$tmp/test"
for r in 100 120;do
 for m in b20 b25 cfaf;do
  case $m in cfaf) p=temp_audit/7951.bin;; *) p=stock25/$m/7951.bin;; esac
  ("$tmp/test" "$p" temp_audit/mask.bin "$d/rate$r.csv" "$tmp/$m$r" 7000000 0 0 16 >"$tmp/$m$r.stdout" 2>"$tmp/$m$r.stderr"; mkdir -p "$d/evidence/$m$r";cp "$tmp/$m$r/"{summary.txt,snapshot_read.csv,context.csv,producer.csv,wire.csv,coverage.csv} "$d/evidence/$m$r/") &
 done
 wait
done
sha256sum stock25/{b20,b25}/7951.bin temp_audit/{7951,mask}.bin coord47/candidate/core58.inc coord47/deps/{board,online}.inc coord47/group_observe.inc "$d/rate100.csv" "$d/rate120.csv" >"$d/SHA256_INPUTS.txt"
