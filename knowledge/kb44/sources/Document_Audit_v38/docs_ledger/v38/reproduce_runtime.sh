#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
D=docs_ledger/v38
tmp=$(mktemp -d);trap 'rm -rf "$tmp"' EXIT
g++ -O2 -fwrapv -std=c++17 -Icoord47/candidate -Icoord47/deps -Idocs_ledger/cmd01_correlation -Icoord47 "$D/loadtrace.cpp" -o "$tmp/test"
for n in b20 b25 cfaf; do
 case $n in cfaf) p=temp_audit/7951.bin;; *) p=stock25/$n/7951.bin;; esac
 (
 "$tmp/test" "$p" temp_audit/mask.bin docs_ledger/cmd01_correlation/rate100.csv "$tmp/$n" 7000000 0 0 16 >"$tmp/$n.stdout" 2>"$tmp/$n.stderr"
 { echo 'event;cycle;pc;next;r8e_old;r8e_new;d2_old;d2_new;v457c;v44ce;r8c;r20;r1c;r22;r24'; grep '^LOADTRACE;' "$tmp/$n.stdout"; } >"$D/$n.loadtrace.csv"
 cp "$tmp/$n/summary.txt" "$D/$n.loadtrace.summary"
 ) &
 case "$n" in b20)p1=$!;; b25)p2=$!;; cfaf)p3=$!;; esac
done
wait "$p1"; wait "$p2"; wait "$p3"
