# Virtual ECU closed loop — suspended prototype

Status: **WIP, NOT WIRED INTO THE HOST, NOT COMPILED OR TESTED**.
The owner reprioritized stock-KW71 warm-up logging before this work was integrated.
This directory is deliberately outside `host/*.cs` and all release/build entrypoints.
No runtime capability is added by these files. `VIRTUAL_MODEL` remains a protocol
model and is not evidence of firmware-driven engine response.

## Finding

The existing map monitor executes native stock B25 instructions and records operand
reads, but accepts only sensor/control frames. The K-line bench accepts map writes,
but is a protocol model. They are separate sessions. A map edited in that protocol
model cannot establish a firmware → actuator → plant response.

## Proposed implementation, not yet an available interface

A separate native worker would permit compare-before-write of the 99
`ranges.inc` calibration bodies, between complete CPU windows. Code, axes and mask
remain immutable. Each edit must be read back, and a subsequent native operand read
must identify the changed address/value/PC/tick. This is virtual calibration-memory
overlay, **not physical Zero Cal RAM**, and must be labelled as such.

One host session would own the CPU, parameterized M50B25 plant, map image/undo,
diagnostic monitors and model-lambda transport. The prototype reuses the existing
`EngineCoupling`, J1/J2 validators and `ApproxM50`, but calibration/polarity and real
start/sustain behaviour are not established.

Proposed authenticated POST routes (`X-Studio`, same origin, explicit user actions):

- `virtual/start/{coolant0to100}/{intake0to50}/user`
- `virtual/state/{run}`, `virtual/log/{run}`, `virtual/diagnostics/{run}`
- `virtual/input/{run}/{pedal0to100}/{load0to60}/{intake0to50}/user`
- `virtual/crank/{run}/user`, `virtual/stop/{run}/user`
- `virtual/map/{run}/{mapId}`
- `virtual/apply/{run}/{mapId}/{expectedWholeMapHex}/{newWholeMapHex}/user`
- `virtual/rollback/{run}/user`
- `virtual/fault/{run}/{fault}/{on|off}/user`, `virtual/clear/{run}/user`
- `virtual/actuator/{run}/idle/user`

`source=VIRTUAL_FIRMWARE` is only valid after the new worker has actually executed;
it must never be assigned to a fake API or the existing protocol model.
Samples should distinguish CPU-observed commands and operand reads from model RPM,
torque, temperatures and lambda. Missing/stale observations are null. Monitor faults
are not firmware KW71 DTCs. No real clear/actuator command or address is inferred.

## Saved draft contents and known incompleteness

- `build_virtual_loop.cjs`: draft generator for a distinct native worker; pins the
  upstream engine source, adds calibration-body compare/apply/readback grammar.
- `VirtualEcuLoop.cs.txt`: draft host session, intentionally excluded from compilation.
  It still references a **not-yet-existing** `ApproxM50.TestIdleOpening` seam.
  It also depends on `BodyHit` and `IStandPipe` from existing host files.
- No `StudioHost.Dispatch` route, worker factory, Windows packaging or asset/pin
  lifecycle is implemented. No UI consumes this draft.
- No map-loop run or diagnostic result has been recorded; none may be claimed.

## Next round, after the first Windows build

1. Review worker grammar, keep source/code/mask identities pinned, add negative tests
   for illegal bodies, stale preimages, malformed reads and OFF image integrity.
2. Implement the missing stopped-idle seam and thread/timeout/disposal handling.
3. Prove cold start and sustained operation using real native CPU output receipts;
   remove legacy host control fallback only for this distinct session.
4. Wire authenticated routes and actual UI controls; do not open any hardware port.
5. Record start → throttle/load → edit → native read of new value → changed ECU
   command → changed modeled shaft → readback-verified undo. Also prove unchanged
   control and edit-without-consumption cases, diagnostics and session isolation.
6. Run targeted/full checks and Windows/AppContainer/UI acceptance separately.
