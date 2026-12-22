# Core interface for redesign

All requests: authenticated `POST /api/...`, existing `X-Studio` key. No auto-connect.

## Map edits
- `/api/kline/connect/{ecu|bench}/{comN|none}/{14400|2400}/{online|ro}/{echo|noecho}/user`
- `/api/kline/state`: `run`, `can_apply`, `native_profile`, `source`, `rollback`, `uncertain`.
- `/api/kline/map/{id}` → `{data:number[]}` complete body. id 1..99.
- `/api/kline/apply/{run}/{id}/{expectedHex}/{newHex}/user`: lowercase complete map bodies. Compares current RAM to expectedHex before writing; stale run/preimage cannot write. Same endpoint for ECU and protocol model.
- `/api/kline/write/{id}/{newHex}` retained for compatibility; use apply for new UI.
- `/api/kline/rollback`: last whole map, readback verified.

Source `VIRTUAL_MODEL` is only a protocol model, NOT running firmware. Native VM profile qualification is separate. Real writes require pinned full-ROM identity; no guessed addresses.

## AutoTune
`LiveAutoTune.report().warnings` lists unknown engine flags. They do not ban live proposals when physical rpm/load/throttle/coolant are available. Offline/archive analysis remains strict. Explicit flags still exclude unsafe states.

Conservative rejection heuristics: rpm <600; or rpm >=1500, load <=5%, lambda >=1.2. These are sample filters, not ECU flag/scaling claims.

AA55 has unqualified physical scales. AEM supplies lambda, not map address or a byte-to-fuel calibration. No automatic RAW×percentage conversion exists: use reviewed map bytes through the same explicit apply interface. Do not label unavailable conversion as a policy ban.
