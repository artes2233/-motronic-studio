#!/bin/bash
set -euo pipefail
D=agent_p24_shutdown
test "$(sha256sum coord51/scenario_final.csv | cut -d' ' -f1)" = b90a5dc1cd9d51ebc4bd0c405184242366ac2c598625d1b10601ac982d072d89
python "$D/make.py" >"$D/core58_p24.inc"
g++ -O2 -fwrapv -std=c++17 -Icoord47/deps "$D/run_valid.cpp" -o "$D/run_valid"
"$D/run_valid" stock25/b20/7951.bin temp_audit/mask.bin 2097152 >"$D/valid_low.log"
"$D/run_valid" stock25/b20/7951.bin temp_audit/mask.bin 0 >"$D/valid_high.log"
"$D/run_valid" stock25/b20/7951.bin temp_audit/mask.bin 2097152 3145728 >"$D/valid_bounce.log"
"$D/run_valid" stock25/b25/7951.bin temp_audit/mask.bin 2097152 >"$D/valid_b25.log"
"$D/run_valid" temp_audit/7951.bin temp_audit/mask.bin 2097152 >"$D/valid_cfaf.log"
python "$D/verify_actual.py" "$D/valid_low.log" "$D/valid_high.log" "$D/valid_bounce.log"
python "$D/verify_actual.py" "$D/valid_b25.log"
python "$D/verify_actual.py" "$D/valid_cfaf.log"
