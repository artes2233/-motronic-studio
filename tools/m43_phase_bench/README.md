# M43 / M1.7.3: independent virtual engine-side event component

Base for comparison: `9ca7090abba3b69bcbb90038825317b719dbeae8`
(branch `claude/fix-old17-stub`).

The present M1.7 bench uses the 80C515 model and measures the existing
grouped-injection/ignition outputs. M1.7.3 needs four separately observed
injector and ignition channels and the 720-degree engine cycle. The BMW 1998
ETM shows distinct injector/coil connections and a camshaft sensor. BMW TIS
specifies firing order 1-3-4-2.

- [BMW E36 1998 ETM (M1.7.3, oxygen/shaft sensors)](https://www.e30tuner.com/assist/m173re/E36_M1p7p3_WiringDiagrams.pdf#page=127)
- [BMW TIS M43 firing order](https://workshop-manuals.com/bmw/3_series_e36/316i_m43_coupe/3_technical_data/12__engine_electrical_system_%28m43%29/12__ignition_wires_spark_plugs/1_td__ignition_harness_spark_plugs_e36/)

`m43_phase.hpp` models logical crank/cam phase, separately accepts timestamped
logical injector and coil edges from an independently valid source, and
accounts for completed pulses per cylinder. It does not generate injection
commands, implement electrical pin assignments, produce a stock cam sensor
waveform or implement any immobilizer/authorization function. No engine RPM
or running status is synthesized from outputs. A closed reporting window does
not discard an ongoing pulse. Tests use explicitly synthetic events only.

## Local verification (Linux, g++ 14.2.0)

```sh
g++ -std=c++17 -O2 -Wall -Wextra -Werror -pedantic test_m43_phase.cpp -o /tmp/m43_phase_test
/tmp/m43_phase_test
```

Observed:
- PASS phase, four-stroke cycle, firing order, stopped RPM.
- PASS four independent output channels, individual duration and dead time.
- PASS pulse across a reporting boundary, no invented outputs.
- PASS invalid inputs and pulse shorter than opening delay.

## Remaining for a real, fully virtual bench

This is a tested engine-side component, NOT an executing virtual ECU.
The 660/661 (and late 277) stock launch remains unverified, and M1.7.3 has
no qualified worker profile. The stock ECU, correct board/peripheral
representation, actual observed cam and cylinder events, and normal paired
authorization must be available before declaring a live source. No firmware
or existing runner code is altered. Do not route this synthetic component
into a live ECU or label it a successful stock start.

## Offline shaft trace comparison

For a recording with a declared shared run/clock and separately recorded CKP/CMP
logical transitions, the existing RPM model can now be exported to a reference
file and compared to the offline recording. See
[usage, schema, and test results (Russian)](../../docs/blocks/M43_OFFLINE_SHAFT_CAPTURE_RU.md).
The comparison is not an ECU runner, does not produce captured data, and cannot
verify physical wiring, voltage, or engine start.
