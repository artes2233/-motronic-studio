#!/bin/bash
set -euo pipefail
ulimit -t 35
ulimit -v 262144
exec ./MotronicStockR3ContinuousLinux stand_zero.boot.csv
