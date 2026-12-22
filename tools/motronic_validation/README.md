# Motronic Studio 1.3.6: verification tools
Base application: `70f23055d0b7d2329079bcda3956cd8ccc26c70f`.

- Windows sources add an opt-in local map-session journal and a read-only KB44 reference export. See [acceptance criteria](../../docs/verification/WINDOWS_MAP_MONITOR_ACCEPTANCE.md). Existing CI/build procedure still applies.
- `preflight136/`: check known Windows application/runtime bytes. It is a static check. `python3 preflight136/test_preflight.py` covers synthetic cases; original-container checks require the authorized originals separately.
- `map_receipt/`: `verify_map_receipt.py` validates a saved journal; `export_map_receipt.py` exports CSV and JSON and labels missing channels. Run `python3 map_receipt/test_receipt.py` and `python3 map_receipt/test_export.py`. Tests generate synthetic receipts; a passing fixture never attests a virtual or physical run.
- `model_migration/`: compare the existing R3 and self-contained P01 model at the controller boundary. Run `python3 -I -B model_migration/test_p01_r3_model_migration.py <repository-root>`. R3 is the math source; the archived copies are not modified.
- `reference_intake/`: `assess_reference.py` gates scoring on labelled observations and separate calibration/holdout captures, then invokes the pinned assessor. Run `python3 reference_intake/test_assess_reference_cli.py`. Templates do not contain vehicle measurements.
- P01 returns structured reasons for `BLOCKED_NATIVE_PROFILE` instead of substituting host values for a guest response.

This branch adds source code, generated documentation, empty templates and synthetic tests only. Training fixtures, archived observations, Windows compile checks and real-time virtual test runs are different kinds of evidence. No real vehicle capture, ROM, runtime executable, or private file link is added here.
