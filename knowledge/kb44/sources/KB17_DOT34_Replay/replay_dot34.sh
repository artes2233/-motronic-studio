#!/bin/sh
# Run in extracted DOT34 directory; RESET08_DIR contains original includes.
# B25 and MASK are exact source15 and source6 BLOBs from KB16.
set -eu
: "${RESET08_DIR:?}" "${B25:?}" "${MASK:?}"
printf '%s  %s\n' 57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822 "$B25" 5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8 "$MASK" | sha256sum -c -
sha256sum -c SHA256SUMS
g++ -O2 -fwrapv -std=c++17 -I "$RESET08_DIR" main.cpp -o vm
python generate.py
./vm "$B25" "$MASK" phase_preserved.csv verify_b25 4000000 0 0 16 > replay_b25.log 2> replay_b25.stderr
cmp verify_b25/summary.txt long_b25-summary.txt
