#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
d=docs_ledger/v46
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
g++ -O2 -fwrapv -std=c++17 -Icoord47/candidate -Icoord47/deps "$d/limiter.cpp" -o "$tmp/limiter"
for m in b20 b25 cfaf; do
 case "$m" in cfaf) r=temp_audit/7951.bin;; *) r=stock25/"$m"/7951.bin;; esac
 "$tmp/limiter" "$r" temp_audit/mask.bin > "$d/$m.csv"
done
