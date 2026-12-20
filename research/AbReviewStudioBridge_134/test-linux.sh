#!/bin/bash
set -euo pipefail
studio=$(realpath "$1")
cd "$(dirname "$0")"
work=$(mktemp -d)
echo "Evidence $work"
cp "$studio"/runtime-win/{7951.bin,mask.bin,stand_zero.boot.csv} qa/{MotronicStockR3ContinuousLinux,observed_worker_guard.sh} "$work/"
chmod +x "$work/MotronicStockR3ContinuousLinux"
compiler=(mcs)
if [[ -f "${MONO_PATH:-}/mcs.exe" ]]; then compiler=(mono "$MONO_PATH/mcs.exe"); fi
"${compiler[@]}" -langversion:5 -optimize+ -platform:x64 -r:System.Web.Extensions -r:System.Windows.Forms -r:System.Drawing -main:MotronicNative.BridgeTests -out:"$work/tests.exe" "$studio"/src/*.cs *.cs qa/BridgeTests.cs
mono "$work/tests.exe" "$studio" "$work"
