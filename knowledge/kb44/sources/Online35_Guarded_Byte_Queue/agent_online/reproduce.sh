#!/bin/sh
set -eu
cd "$(dirname "$0")"
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
sha256sum -c SHA256SUMS
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic test.cpp -o "$d/test"
"$d/test" inputs/b20.csv inputs/b25.csv inputs/cfaf.csv > "$d/replay.log" 2> "$d/trace.log"
cmp test.log "$d/replay.log"
echo REPLAY_PASS
