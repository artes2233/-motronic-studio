#!/bin/bash
set -eu
g++ -O2 -std=c++17 -I"$1/native-source" test.cpp -o test
