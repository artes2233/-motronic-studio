#!/bin/bash
set -euo pipefail
d="$1"
mkdir -p logs
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
g++ -O2 -std=c++17 -I"$d/native-source" probe.cpp -o "$tmp/probe"
for x in LOCKED ZERO P951;do
 case "$x" in
  LOCKED) rom="$d/951_Full_Online_B25_RAMFIX4_PURE_RAM_LOCKED.bin";;
  ZERO) rom="$d/7951_B25_DUAL_KLINE_BOOTWIN_ZERO_CAL.bin";;
  P951) rom="$2";;
 esac
 for e in 0 1;do for p in quiet guarded passive;do
  "$tmp/probe" "$rom" "$d/runtime-win/mask.bin" "$d/runtime-win/stand_zero.boot.csv" "$e" "$p" >"logs/${x}_${e}_$p.csv"
 done;done
done
