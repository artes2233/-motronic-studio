#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
d=docs_ledger/v33
tmp=$(mktemp -d)
trap 'rm -rf "$tmp" "$d/native_observer.tmp.cpp"' EXIT
python "$d/patch_native.py"
g++ -O2 -fwrapv -std=c++17 -Icoord47/candidate -Icoord47/deps -Icoord51 -Icoord47 "$d/native_observer.tmp.cpp" -o "$tmp/native"
for n in b20 b25 cfaf; do
 case $n in cfaf) p=temp_audit/7951.bin;; *) p=stock25/$n/7951.bin;; esac
 GROUP_MODE=2 "$tmp/native" "$p" temp_audit/mask.bin coord51/scenario_final.csv "$tmp/$n" 6500000 0 0 16 >"$tmp/$n.raw" 2>"$tmp/$n.stderr"
 cmp "$tmp/$n/coverage.csv" coord51/final/"$n"/coverage.csv
 cmp "$tmp/$n/memory.bin" coord51/final/"$n"/memory.bin
 grep '^DW,' "$tmp/$n.raw" >"$d/$n.native.csv"
 grep '^status=' "$tmp/$n.raw" >"$d/$n.native.log"
done
sha256sum coord51/{main.cpp,scenario_final.csv,group_client.inc} coord47/deps/{tests,online,timing}.inc coord47/group_observe.inc >"$d/NATIVE_INPUTS_SHA256.txt"
