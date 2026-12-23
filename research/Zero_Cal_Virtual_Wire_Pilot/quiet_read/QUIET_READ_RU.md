# First qualified read on a quiet virtual wire

A disposable, private Zero Cal test image emits an initial telemetry frame, lets the ordinary echo handler consume its last byte, and can start the existing response after the read request is accepted. This does not preserve continuous telemetry. No firmware image, firmware patch, executable, mask, or raw transcript is included here. Original Zero Cal and Studio Alpha 5 are unchanged.

Six schedules were compared in one 12 MHz software UART harness. The original returned **0/6** and registered an RX overrun on every attempt. The quiet image returned **3/6**. The three tighter schedules still overran; in the three wider schedules, the usual client accepted the single F20A calibration byte at `0x582C` as `0x55`. The test observes the same RAM byte in the existing guest response routine and matches each TX and RX byte through the virtual wire with a valid response checksum. It distinguishes the header, which can precede the actual memory read, from payload TX, which must follow it. Every successful run ended with a clean OFF.

These are read-only laboratory results at the recorded virtual UART timing, not a nominal 14,400-baud adapter test, live logging plus tuning, proof across the catalog, or evidence of ECU compatibility on a vehicle. No RAM write commands or direct RAM changes were performed by the harness. Next acceptance criterion: repeat qualified reads with telemetry resuming between requests, before considering any write tests.

`verify_quiet_wire_trace.py` runs offline on an original local capture; it exercises no transport. Verified on three full positive captures and rejected the baseline-overrun capture. The compact receipt supplies the decisive ticks and capture SHA-256.
