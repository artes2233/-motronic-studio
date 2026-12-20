#!/usr/bin/env bash
set -euo pipefail
if [[ -d agent_uart_path ]]; then cd agent_uart_path; fi
python3 gen.py
g++ -std=c++17 -O2 -fwrapv -I../agent_rpm_scale -I../coord47/candidate -I../coord47/deps -I../coord47 main.cpp -o native
for n in b20 b25 cfaf;do
 r=../stock25/$n/7951.bin; [[ $n != cfaf ]] || r=../temp_audit/7951.bin
 out=run-$n
 if [[ -d $out && ! -e $out/memory.bin ]]; then mv "$out" "$out.bundled";fi
 if [[ ! -d $out ]]; then ./native "$r" ../temp_audit/mask.bin ../agent_rpm_scale/scenario.csv "$out" 5500000 0 0 16 > "$n.stdout" 2> "$n.log";fi
done
out=run-b25-rb8-high
if [[ -d $out && ! -e $out/memory.bin ]]; then mv "$out" "$out.bundled";fi
if [[ ! -d $out ]];then NINTH_HIGH=1 ./native ../stock25/b25/7951.bin ../temp_audit/mask.bin ../agent_rpm_scale/scenario.csv "$out" 5500000 0 0 16 > b25-rb8-high.stdout 2> b25-rb8-high.log;fi
python3 verify.py
