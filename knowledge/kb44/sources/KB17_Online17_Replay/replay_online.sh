#!/bin/sh
# Run in extracted original Online v17 folder with input4.bin from source4 first half.
set -eu
printf '%s  input4.bin\n' cb85d8f2aa695c89ba3a10d5b97ac07ac816b86beb9221d2c6ecff9ab511ad02 | sha256sum -c -
g++ -std=c++17 -O2 emit.cpp -o emit
./emit > replay_emit.log
python test_host.py > replay_host.log
printf '%s  uart.bin\n' e4b54dc393a83a2c51b23f4e4613c2d13bb9b29a9fc8cea5ed8b2c42441df2ca | sha256sum -c -
cmp replay_emit.log emit.log
cmp replay_host.log host.log
