#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
g++ -O2 -std=c++17 -fwrapv -I. observe.cpp -o native
awk -F';' '$1>=1540887700&&!a {print "1540887700;ADC;2;1000";a=1} $1>=1541280000&&!b {print "1541280000;ADC;2;333";b=1} {print}' base.events > long.events
./native cfaf.bin mask.bin long.events 116000000 long.csv > long.log
python verify.py > verify.json
