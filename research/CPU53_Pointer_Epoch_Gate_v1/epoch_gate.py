#!/usr/bin/env python3
"""Archive-only assessment of the original CPU53 stock pointer-group observation.

No VM launch, transport, guest mutation, address input, or writable result.
A historical READY is a statement about the exact cursor, not about a system now.
"""
from dataclasses import asdict, dataclass, replace
from pathlib import Path
import argparse
import collections
import hashlib
import io
import json
import struct
import sys
from types import MappingProxyType
import zipfile

ARCHIVE_LEN = 2_813_248
ARCHIVE_SHA = "118ddb31e46d7c88fab9584283bd88c665482cec3a372de1edb40f6f8999fb05"
ROM_SHA = "57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK_SHA = "5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
TRACE = "boot/watch/ram_access.bin"
START = "boot/watch/ram_start.bin"
END = "boot/watch/ram_end.bin"
WINDOW = "boot/watch/ram_window.csv"
SUMMARY = "boot/watch/summary.txt"
PINS = "input_pins.json"
SCENARIO = "boot/scenario.csv"
MEMBERS = {
    TRACE: (2_613_168, "81ee00639e068014aa18ad13aa0fe6988041b6bbc69494f1dd752ddec0b5c620"),
    START: (8424, "f20683f4e5815b759d3553961d13d2dddfb16987d5cfaf38eaa852bcc614ebed"),
    END: (8424, "67cb4bfb703fb6490cddb70f4586a1cd89ccec086b177fe2834446f922629a40"),
    WINDOW: (192, "e48a086ea9d7e87a891bf899256e35af0e73f4ec466a254812c959029a2fd80d"),
    SUMMARY: (250, "535742100a1ca58ebe5508e56841d2eccd951b8e5298f456faedf4202810eba2"),
    PINS: (566, "5fe6f46987f18ff1f964e199abb9e7a75f53ea601cdc98379c07db77f98e5512"),
    SCENARIO: (292252, "86f955220e8755488cc237c6e5392763c8af954d198df59e19954870ff4fa93a"),
    "boot/src/watch.inc": (2931, "0b1d7307e2576c89808b1c7ccb4c2c75226b884d93a45dc2ebc4c4a1d3ad1c40"),
    "boot/src/bench_watch.cpp": (9618, "3ea3f78fe8151115be59d0c2e4a9c607676800681a13123c72adcd72e459c40e"),
    "boot/src/core58.inc": (108980, "496e40bfc559cf1571e53ee669c390733d961e44fecb2735ee9ed67d194d7e86"),
}
WATCH = tuple(range(0x68, 0x70))
WORD_STARTS = {0x68, 0x6A, 0x6C, 0x6E}
LOADER = ((0x2F6B, 0x69), (0x2F74, 0x68), (0x2F79, 0x6B), (0x2F7D, 0x6A),
          (0x2F85, 0x6D), (0x2F8E, 0x6C), (0x2F91, 0x6F), (0x2F95, 0x6E))
LOADER_PCS = frozenset(p for p, _ in LOADER)
RF_RECORD = struct.Struct("<QIHHH6B")
FIRST_CYCLE, FIRST_STEP, LAST_CYCLE, LAST_STEP, RECORDS = 0, 0, 36_000_004, 2_665_556, 108_882
REQUEST_SCHEMA = "motronic405-pointer-epoch-query.v1"
STATUS_SCHEMA = "motronic405-pointer-epoch-status.v1"
READY = "READY_OBSERVED_COHERENT"
MIXED = "BLOCK_MIXED_ORIGIN"
INCOMPLETE = "BLOCK_INCOMPLETE_EPOCH"
UNKNOWN = "UNKNOWN_EVIDENCE"
UNKNOWN_PHASE = "UNKNOWN_PHASE"
SAFE_FIELDS = {
    "permitted_write": False, "current_or_live_state": False,
    "atomicity_proven": False, "free_sram_proven": False,
}

class EvidenceError(ValueError):
    """Typed refusal instead of a permissive partial result."""
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason

def require(ok, reason):
    if not ok:
        raise EvidenceError(reason)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def hx(value):
    return f"{value:04X}"

@dataclass(frozen=True, slots=True)
class _Domain:
    mode: str
    run_id: str
    profile_id: str
    archive_sha256: str
    evidence_phase: str

CPU53 = _Domain(
    "ARCHIVED_STOCK_VM",
    "cpu53-boot-watch@" + ARCHIVE_SHA,
    "B25_7951_CPU53_STOCK_WATCH",
    ARCHIVE_SHA,
    "BOUNDED_STOCK_WATCH_NO_UART_CLIENT",
)
REQUEST_KEYS = frozenset((*asdict(CPU53), "schema", "sequence", "cycle", "step"))

@dataclass(frozen=True, slots=True)
class _Byte:
    seq: int                    # original zero-based raw record ordinal
    cycle: int
    step: int
    pc: int
    requested: int
    addr: int
    width: int
    hook_phase: int
    hook_irq: int
    write: int
    old: int
    raw: int

@dataclass(frozen=True, slots=True)
class _Origin:
    event: _Byte
    epoch: int | None           # None: a store outside this family of refreshes

@dataclass(frozen=True, slots=True)
class _State:
    raw: tuple
    origins: tuple
    epoch: int = 0
    progress: int = 0
    phase: str = "UNESTABLISHED"
    opening: _Byte | None = None
    closing: _Byte | None = None
    last_completed: int | None = None

@dataclass(frozen=True, slots=True)
class _Frame:
    op: tuple
    state: _State

def _point(e):
    if e is None:
        return None
    return {"sequence": e.seq, "cycle": e.cycle, "step": e.step, "pc_hex": hx(e.pc)}

def _origin(o, epoch):
    if o is None:
        return {"kind": "INITIAL_SNAPSHOT_NO_WRITER_WITNESS", "epoch": None, "relative": "UNQUALIFIED"}
    if o.epoch is None:
        kind, relative = "STOCK_STORE_OUTSIDE_2EF3", "UNQUALIFIED"
    else:
        kind = "OBSERVED_2EF3_STORE"
        if o.epoch == epoch:
            relative = "CURRENT"
        elif o.epoch == epoch - 1:
            relative = "PREVIOUS"
        else:
            relative = "OLDER"
    return {"kind": kind, "relative": relative, "epoch": o.epoch, "at": _point(o.event),
            "register_byte_hex": hx(o.event.addr), "raw": o.event.raw}

def _ready(state):
    return (state.phase == "COMPLETE" and state.epoch > 0 and
            state.progress == len(WATCH) and state.closing is not None and
            all(o is not None and o.epoch == state.epoch for o in state.origins))

def _describe(domain, frame):
    st, op = frame.state, frame.op
    e = op[-1]
    ready = _ready(st)
    read = None
    known_mixed = False
    unknown_read_origin = False
    if not e.write:
        low, high = (st.origins[r.addr - WATCH[0]] for r in op)
        relations = tuple(_origin(o, st.epoch) for o in (low, high))
        known = [o.epoch for o in (low, high) if o is not None and o.epoch is not None]
        known_mixed = len(known) == 2 and known[0] != known[1]
        unknown_read_origin = len(known) != 2
        read = {"pointer_register_hex": hx(op[0].addr), "byte_sequences_low_high": [r.seq for r in op],
                "raw_unsigned_u16": op[0].raw | (op[1].raw << 8),
                "relation_low_high": "_".join(o["relative"] for o in relations),
                "same_known_epoch": len(known) == 2 and known[0] == known[1],
                "mixed_known_epoch": known_mixed, "origins_low_high": relations}
    if known_mixed:
        status, reason = MIXED, "READ_BYTES_FROM_DISTINCT_OBSERVED_REFRESH_EPOCHS"
    elif unknown_read_origin:
        status, reason = UNKNOWN, "READ_HAS_UNQUALIFIED_BYTE_ORIGIN"
    elif st.phase == "INCOMPLETE":
        status, reason = INCOMPLETE, "GROUP_WAITING_FOR_ALL_EIGHT_ORDERED_STORES"
    elif ready:
        status, reason = READY, "EIGHT_CURRENT_ORIGINS_AT_THIS_ARCHIVED_CURSOR"
    else:
        status, reason = UNKNOWN, "NO_STILL_VALID_COMPLETE_GROUP"

    return {"schema": STATUS_SCHEMA, "status": status, "reason": reason,
            **SAFE_FIELDS, "source": asdict(domain), "cursor": _point(e),
            "operation": {"kind": "WRITE" if e.write else "READ_WORD",
                          "bytes": [r.seq for r in op], "hook_phase_raw": e.hook_phase,
                          "hook_irq_raw": e.hook_irq, "scope_is_lifecycle_detection": False},
            "group": {"state": st.phase, "coherent_at_observed_cursor": ready,
                      "epoch": st.epoch or None, "last_completed_epoch": st.last_completed,
                      "opened_at": _point(st.opening), "completed_at": _point(st.closing),
                      "pending_loader_stores": (len(WATCH) - st.progress if
                                                 st.phase in ("COMPLETE", "INCOMPLETE") else None),
                      "register_bytes": [{"address_hex": hx(a), "raw": v,
                                          "origin": _origin(o, st.epoch)}
                                         for a, v, o in zip(WATCH, st.raw, st.origins)]},
            "read_word": read}

def _refusal(reason, *, phase=False):
    return {"schema": STATUS_SCHEMA, "status": UNKNOWN_PHASE if phase else UNKNOWN,
            "reason": reason, **SAFE_FIELDS, "group": None, "cursor": None}

class _Replay:
    """Internal checked observation reducer. No public arbitrary event endpoint."""
    def __init__(self, domain, start, first_cycle=0, first_step=0,
                 last_cycle=LAST_CYCLE, last_step=LAST_STEP):
        require(len(start) == len(WATCH) and all(type(v) is int and 0 <= v <= 255 for v in start),
                "INVALID_INITIAL_RF_SNAPSHOT")
        self.domain = domain
        self.state = _State(tuple(start), (None,) * len(WATCH))
        self.expected_seq, self.last_cycle, self.last_step = 0, first_cycle, first_step
        self.max_cycle, self.max_step = last_cycle, last_step
        self.error = None
        self.frames = {}

    def add(self, op, domain):
        require(self.error is None, "LATCHED_EVIDENCE_GAP")
        try:
            require(domain.evidence_phase == self.domain.evidence_phase, "UNTRUSTED_PHASE_TRANSITION")
            require(domain == self.domain, "MIXED_RUN_PROFILE_OR_SOURCE")
            self._add(op)
        except EvidenceError as exc:
            self.error = exc.reason
            raise

    def _add(self, op):
        require(len(op) in (1, 2), "INVALID_OPERATION_WIDTH")
        first = op[0]
        require(first.width == len(op), "PARTIAL_OPERATION")
        require(first.write in (0, 1) and (first.write or len(op) == 2), "UNEXPECTED_BYTE_READ_OR_KIND")
        if len(op) == 2:
            require(first.addr in WORD_STARTS and op[1].addr == first.addr + 1, "WORD_ADDRESS_ORDER")
        for j, e in enumerate(op):
            require(e.seq == self.expected_seq + j, "STALE_OR_MISSING_RECORD")
            require(self.last_cycle <= e.cycle < self.max_cycle and
                    self.last_step <= e.step < self.max_step, "STALE_OR_OUTSIDE_WATCH_CURSOR")
            require((e.cycle, e.step, e.pc, e.width, e.hook_phase, e.hook_irq, e.write) ==
                    (first.cycle, first.step, first.pc, first.width, first.hook_phase, first.hook_irq, first.write),
                    "SPLIT_OPERATION_CONTEXT")
            require((e.hook_phase, e.hook_irq) == (2, 255), "UNTRUSTED_CPU_HOOK_PHASE")
            require(e.requested == e.addr and e.addr in WATCH, "RF_ADDRESS_OR_ALIAS_UNPROVEN")
            require(type(e.raw) is int and 0 <= e.raw <= 255 and self.state.raw[e.addr - WATCH[0]] == e.old,
                    "OBSERVED_OLD_VALUE_MISMATCH")
            require(e.write or e.old == e.raw, "OBSERVED_READ_VALUE_MISMATCH")

        if first.write:
            self._apply_observed_stores(op)
        self.expected_seq += len(op)
        self.last_cycle, self.last_step = first.cycle, first.step
        self.frames[op[-1].seq] = _Frame(op, self.state)

    def _apply_observed_stores(self, op):
        st, first = self.state, op[0]
        writer_epoch = None
        if first.pc in LOADER_PCS:
            require(len(op) == 1, "LOADER_BYTE_WIDTH_REQUIRED")
            if st.phase == "INCOMPLETE":
                idx = st.progress
                require(LOADER[idx] == (first.pc, first.addr), "INCOMPLETE_REORDERED_REFRESH")
            else:
                idx = 0
                require(LOADER[0] == (first.pc, first.addr), "LOADER_START_NOT_OBSERVED")
                st = replace(st, epoch=st.epoch + 1, progress=0, phase="INCOMPLETE",
                             opening=first, closing=None)
            writer_epoch = st.epoch
            st = replace(st, progress=idx + 1)
        else:
            require(st.phase != "INCOMPLETE", "NONLOADER_STORE_INTERRUPTED_REFRESH")
            # Even writing an identical byte takes away the older epoch's proof.
            st = replace(st, phase="INVALIDATED", progress=0, closing=None)

        raw, origins = list(st.raw), list(st.origins)
        for e in op:
            i = e.addr - WATCH[0]
            raw[i], origins[i] = e.raw, _Origin(e, writer_epoch)
        st = replace(st, raw=tuple(raw), origins=tuple(origins))
        if writer_epoch and st.progress == len(WATCH):
            st = replace(st, phase="COMPLETE", closing=first, last_completed=st.epoch)
            require(_ready(st), "GROUP_ORIGIN_INCOMPLETE")
        self.state = st

    def seal(self, end, expected_records):
        require(self.error is None, "LATCHED_EVIDENCE_GAP")
        require(self.expected_seq == expected_records, "INCOMPLETE_TRACE_RECORDS")
        require(self.state.phase != "INCOMPLETE", "UNFINISHED_AT_WATCH_END")
        require(self.state.raw == tuple(end), "RF_END_SNAPSHOT_MISMATCH")
        return self.frames

def _verified_archive(path):
    try:
        with Path(path).open("rb") as f:
            raw_zip = f.read(ARCHIVE_LEN + 1)
    except OSError as exc:
        raise EvidenceError("SOURCE_ARCHIVE_UNAVAILABLE") from exc
    require(len(raw_zip) == ARCHIVE_LEN and digest(raw_zip) == ARCHIVE_SHA, "SOURCE_ARCHIVE_PIN_MISMATCH")
    try:
        with zipfile.ZipFile(io.BytesIO(raw_zip)) as z:
            names = z.namelist()
            require(len(names) == len(set(names)), "DUPLICATE_ARCHIVE_MEMBERS")
            data = {}
            for name, (size, sha) in MEMBERS.items():
                require(z.getinfo(name).file_size == size, "SOURCE_MEMBER_SIZE_MISMATCH")
                blob = z.read(name)
                require(len(blob) == size and digest(blob) == sha, "SOURCE_MEMBER_PIN_MISMATCH")
                data[name] = blob
    except (OSError, KeyError, zipfile.BadZipFile) as exc:
        raise EvidenceError("UNREADABLE_PINNED_ARCHIVE") from exc
    pins = json.loads(data[PINS])
    require((pins["B25"], pins["mask"], pins["scenario"]) == (ROM_SHA, MASK_SHA, MEMBERS[SCENARIO][1]),
            "CPU53_ARCHIVED_PROFILE_PIN_MISMATCH")
    head, start, end = data[WINDOW].decode("ascii").splitlines()
    watch_hex = ",".join(hx(a) for a in WATCH)
    require((head, start, end) == (
        "boundary;step;tick;pc;records;mirror_mask;watch_hex",
        f"start;{FIRST_STEP};{FIRST_CYCLE};2080;0;8191;{watch_hex}",
        f"end;{LAST_STEP};{LAST_CYCLE};dae1;{RECORDS};8191;{watch_hex}"
    ), "CPU53_WATCH_SCOPE_MISMATCH")
    summary = dict(w.split("=", 1) for w in data[SUMMARY].decode("ascii").split())
    require(all(summary.get(k) == v for k, v in dict(
        status="complete", steps=str(LAST_STEP), model_cycles=str(LAST_CYCLE),
        events="17503/17503", resets="0", watchdog="0", HSI_lost="0", HSO_overwrite="0",
        overruns="0", collisions="0", ROM_check="PASS", mask="stock_B25",
        offline_no_uart_client="1").items()), "CPU53_TERMINAL_OR_EVIDENCE_PHASE_MISMATCH")
    return data

_CPU53_VERIFIED = object()

class Cpu53Gate:
    """A sealed validator for the exact CPU53 archive. Historical probes, not live ingestion."""
    @classmethod
    def open(cls, cpu53_zip):
        data = _verified_archive(cpu53_zip)
        select = lambda b: tuple(b[a - 0x18] for a in WATCH)
        stream = iter(enumerate(RF_RECORD.iter_unpack(data[TRACE])))
        reader = _Replay(CPU53, select(data[START]), FIRST_CYCLE, FIRST_STEP, LAST_CYCLE, LAST_STEP)
        for n, fields in stream:
            first = _Byte(n, *fields)
            op = (first,)
            if first.width == 2:
                nxt = next(stream, None)
                require(nxt is not None, "PARTIAL_OPERATION")
                op += (_Byte(nxt[0], *nxt[1]),)
            reader.add(op, CPU53)
        return cls(reader.seal(select(data[END]), RECORDS), _CPU53_VERIFIED)

    def __init__(self, frames, verified_token=None):
        require(verified_token is _CPU53_VERIFIED, "USE_PINNED_ARCHIVE_FACTORY")
        self._frames = MappingProxyType(frames)

    def request_for(self, sequence):
        require(type(sequence) is int and sequence in self._frames, "NO_FULL_OBSERVED_OPERATION_AT_SEQUENCE")
        event = self._frames[sequence].op[-1]
        return {"schema": REQUEST_SCHEMA, **asdict(CPU53),
                "sequence": event.seq, "cycle": event.cycle, "step": event.step}

    def assess(self, request):
        if type(request) is not dict or set(request) != REQUEST_KEYS or request["schema"] != REQUEST_SCHEMA:
            return _refusal("INVALID_QUERY_SCHEMA_OR_FIELDS")
        if request["evidence_phase"] != CPU53.evidence_phase:
            return _refusal("REQUESTED_LIFECYCLE_PHASE_NOT_COVERED", phase=True)
        for key, expected in asdict(CPU53).items():
            if request[key] != expected:
                return _refusal("QUERY_RUN_PROFILE_OR_ARCHIVE_DOES_NOT_MATCH")
        if any(type(request[k]) is not int for k in ("sequence", "cycle", "step")):
            return _refusal("INVALID_EXACT_CURSOR_TYPES")
        frame = self._frames.get(request["sequence"])
        if frame is None:
            return _refusal("NO_FULL_OBSERVED_OPERATION_AT_SEQUENCE")
        e = frame.op[-1]
        if (request["cycle"], request["step"]) != (e.cycle, e.step):
            return _refusal("STALE_OR_MIXED_CURSOR")
        return _describe(CPU53, frame)

    def report(self):
        epoch_rows, internal_reads = [], []
        by_generation = collections.defaultdict(collections.Counter)
        other_store_results = []
        loader_results = collections.Counter()
        for f in self._frames.values():
            st, e = f.state, f.op[-1]
            if e.write:
                status = _describe(CPU53, f)["status"]
                if e.pc in LOADER_PCS:
                    loader_results[status] += 1
                else:
                    other_store_results.append(status)
            if e.write and st.closing is e and _ready(st):
                epoch_rows.append({"epoch": st.epoch, "first_store": _point(st.opening),
                                   "last_store": _point(st.closing), "status_at_last_store": READY,
                                   "permitted_write": False})
            if not e.write and st.phase == "INCOMPLETE":
                out = _describe(CPU53, f)
                internal_reads.append(out)
                by_generation[st.epoch][out["status"]] += 1
        for row in epoch_rows:
            row["incomplete_read_status_counts"] = dict(by_generation.get(row["epoch"], {}))
        return {"schema": "motronic405-pointer-epoch-archive-report.v1", **SAFE_FIELDS,
                "source": asdict(CPU53),
                "scope": {"start_cycle": FIRST_CYCLE, "start_step": FIRST_STEP, "end_cycle": LAST_CYCLE,
                          "end_step": LAST_STEP, "exact_archive_bytes": ARCHIVE_LEN,
                          "rom_sha256_upstream": ROM_SHA, "mask_sha256_upstream": MASK_SHA,
                          "actual_rom_or_mask_loaded_by_this_tool": False,
                          "phase_is_capture_context_not_lifecycle_state": True,
                          "unsupported_phases": ["FACTORY_DIAGNOSTIC", "SHUTDOWN", "RESET_TRANSITION", "LIVE"],
                          "members": {n: {"bytes": p[0], "sha256": p[1]} for n, p in MEMBERS.items()}},
                "counts": {"original_byte_records": RECORDS, "operation_boundaries": len(self._frames),
                           "completed_archived_epochs": len(epoch_rows),
                           "epochs_with_incomplete_reads": len(by_generation),
                           "reads_while_incomplete": len(internal_reads),
                           "incomplete_read_statuses": dict(collections.Counter(o["status"] for o in internal_reads)),
                           "incomplete_read_relations": dict(collections.Counter(
                                o["read_word"]["relation_low_high"] for o in internal_reads)),
                           "loader_store_boundary_statuses": dict(loader_results),
                           "nonloader_store_statuses": dict(collections.Counter(other_store_results))},
                "epochs": epoch_rows, "reads_while_incomplete": internal_reads}

def _unique(items):
    out = {}
    for k, v in items:
        require(k not in out, "DUPLICATE_QUERY_KEY")
        out[k] = v
    return out

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cpu53", required=True, type=Path, help="exact CPU53 archive")
    sel = p.add_mutually_exclusive_group()
    sel.add_argument("--seq", type=int, help="local archive probe of an exact operation end record")
    sel.add_argument("--query", type=Path, help="read a complete v1 JSON query instead of a report")
    args = p.parse_args(argv)
    try:
        gate = Cpu53Gate.open(args.cpu53)
        if args.query is not None:
            with args.query.open("rb") as f:
                blob = f.read(8193)
            require(len(blob) <= 8192, "QUERY_BYTES_LIMIT")
            out = gate.assess(json.loads(blob.decode("utf-8"), object_pairs_hook=_unique))
        elif args.seq is not None:
            out = gate.assess(gate.request_for(args.seq))
        else:
            out = gate.report()
    except EvidenceError as exc:
        out = _refusal(exc.reason)
    except (ValueError, OSError, RecursionError):
        out = _refusal("UNREADABLE_QUERY_OR_EVIDENCE")
    print(json.dumps(out, sort_keys=True, indent=2, ensure_ascii=True))
    status = out.get("status")
    if status in {UNKNOWN, UNKNOWN_PHASE}:
        return 2
    if status in {MIXED, INCOMPLETE}:
        return 3
    return 0

if __name__ == "__main__":
    sys.exit(main())
