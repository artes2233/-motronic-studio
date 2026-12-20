#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
# Rebuild from included passive observer sources; no hardware or network.
echo '57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822  inputs/7951.bin' | sha256sum -c -
echo '5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8  inputs/mask.bin' | sha256sum -c -
mkdir replay_observer
g++ -O2 -std=c++17 instrument/bench.cpp -o replay_observer/bench405
for c in base high low; do
 mkdir "replay_observer/$c"
 (ulimit -t 25 -v 524288 -f 32768 -c 0; timeout 35 replay_observer/bench405 inputs/7951.bin inputs/mask.bin "$c/scenario.csv" "replay_observer/$c" 36000000) | tee "replay_observer/$c/native.log"
 for f in trace.csv adc_conversions.csv bus_outputs.csv exchange.csv speed.csv maps.csv diagnostics.csv engine_status.csv summary.txt; do cmp "$c/$f" "replay_observer/$c/$f"; done
 cmp "obs_$c/ram_access.csv" "replay_observer/$c/ram_access.csv"
 echo "$c: 10 outputs exact"
done
