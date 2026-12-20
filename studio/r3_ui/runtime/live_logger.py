#!/usr/bin/env python3
"""No-socket terminal Logger for one fresh, fixed R3 virtual DME31 session."""
from __future__ import annotations

import argparse
import csv
from decimal import Decimal
import hashlib
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import uuid
import zipfile

MATRIX_SHA = "b23f7b7919959330cc9d405a494cbde6deb833bc4cdbed1756d0b7a12882528a"
R3_BRIDGE_SHA = "018cd09359277cfc18ad6c99873430b4a075f8bc04c14eed090e2c4e916d9aa7"
MODEL_HOST_SHA = "e207798d99fc1e13588d67573ec08ef3b211e23665013b5ba96fb96c45b8520d"
ROM_SHA = "57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK_SHA = "5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
PRG_SHA = "e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b"
SOURCE = "VIRTUAL_DME31_FRESH"
CLOCK = "R3_MODEL_RESPONSE_TICK"
SCOPE = "Синтетический wake · не ADS K+L · только виртуальный стенд"
SCHEMA = "motronic405.r3-live-logger/v1"
MODEL_SCENARIO = "demo"
COUNT = 120
MEMBERS = (
    "7951.bin", "DME31.prg", "board.inc", "core58.inc", "dme31.py",
    "engine_dme31_bridge.py", "engine_physics.py", "mask.bin",
    "normal_dme31.json", "prg_named_scale.py", "stock_405_model_host.cpp",
)
CHANNELS = {
    "rpm": ("STATUS_MOTORDREHZAHL", "Обороты, диагностический RAW"),
    "coolant": ("STATUS_MOTORTEMPERATUR", "Температура двигателя, диагностический RAW"),
    "iat": ("STATUS_AN_LUFTTEMPERATUR", "Температура воздуха, диагностический RAW"),
    "maf": ("STATUS_LMM_VOLT", "ДМРВ, диагностический RAW"),
    "tps": ("STATUS_DKP_VOLT", "ДПДЗ, диагностический RAW"),
    "battery": ("STATUS_UBATT", "Напряжение питания, диагностический RAW"),
    "spark": ("STATUS_ZUENDWINKEL", "Угол зажигания, диагностический RAW"),
    "lambda": ("STATUS_L_SONDE", "Лямбда-зонд, диагностический RAW"),
}
ORDER = tuple(name for name, _ in CHANNELS.values())
ROW_FIELDS = (
    "epoch", "slot", "sequence", "job", "request_tick", "response_tick",
    "raw", "raw_encoding", "diagnostic_display", "diagnostic_unit",
)
CSV_FIELDS = ("run_id", "source_kind", "clock", "quality") + ROW_FIELDS

def digest(b):
    return hashlib.sha256(b).hexdigest()

def need(ok, code):
    if not ok:
        raise ValueError(code)

def read_matrix(p):
    with p.open("rb") as f:
        raw = f.read(1_048_577)
    need(len(raw) <= 1_048_576 and digest(raw) == MATRIX_SHA, "MATRIX_SHA_MISMATCH")
    return raw

def patched_bridge(src):
    need(digest(src) == R3_BRIDGE_SHA, "R3_SOURCE_PIN")
    # Exactly two insertion points in this pinned R3 source. The worker, decoder,
    # transaction handling, schedule and stock inputs remain byte-for-byte original.
    edits = (
        (
            b"def capture(root,name,worker,scales,scen,feedback=True,fault=False,count=120):",
            b"def capture(root,name,worker,scales,scen,feedback=True,fault=False,count=120,on_point=None):",
        ),
        (
            b"                        rows.append(row);plant.consume(row)\n",
            b"                        rows.append(row);plant.consume(row)\n"
            b"                        if on_point is not None:\n"
            b"                            on_point(MappingProxyType(row.copy()), p.poll() is None)\n",
        ),
    )
    for before, after in edits:
        need(src.count(before) == 1, "R3_OBSERVER_LOCATION")
        src = src.replace(before, after, 1)
    return src

def prepare_stage(raw, stage):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for name in MEMBERS:
            b = z.read("tools/r3/" + name)
            if name == "engine_dme31_bridge.py":
                b = patched_bridge(b)
            elif name == "stock_405_model_host.cpp":
                need(digest(b) == MODEL_HOST_SHA, "R3_NATIVE_SOURCE_PIN")
            (stage / name).write_bytes(b)

def select_row(row):
    return {k: row[k] for k in ROW_FIELDS}

def jline(record):
    return json.dumps(record, ensure_ascii=True, allow_nan=False, separators=(",", ":")) + "\n"

def plot(points, title, width=52, height=7):
    """A plot of actual RAW samples at response ticks, with no interpolation."""
    if not points:
        return [title, "  Пока нет подтверждённых точек этого канала."]
    values = [p["raw"] for p in points]
    lo = min(values)
    hi = max(values)
    if lo == hi:
        lo = max(0, lo - 1)
        hi = hi + 1
    first, last = points[0]["response_tick"], points[-1]["response_tick"]
    grid = [[" "] * width for _ in range(height)]
    for p in points:
        x = (width - 1) * (p["response_tick"] - first) // max(1, last - first)
        y = (height - 1) - (height - 1) * (p["raw"] - lo) // (hi - lo)
        grid[y][x] = "*"
    left = (" " * 5 + "+")
    right = ("+" if first != last else "")
    lines = [title]
    for i in range(height):
        n = str(hi if i == 0 else lo) if i in (0, height - 1) else ""
        lines.append(f"{n:>5}|{''.join(grid[i])}|")
    lines.extend((left + "-" * width + right,
                  f"       {first} … {last} (такты конца ответа модели)"))
    return lines

class Logger:
    def __init__(self, stream, graph_stream, channel, inject_refusal):
        self.stream = stream
        self.graph_stream = graph_stream
        self.tty = graph_stream.isatty()
        self.channel, self.title = CHANNELS[channel]
        self.run_id = uuid.uuid4().hex
        self.t0 = time.monotonic_ns()
        self.state = "STARTING"
        self.n_events = 0
        self.points = []
        self.selected = []
        self.inject_refusal = inject_refusal

    def emit(self, event, **body):
        e = dict(schema=SCHEMA, event=event, event_seq=self.n_events,
                 run_id=self.run_id, source_kind=SOURCE, clock=CLOCK,
                 host_elapsed_ns=time.monotonic_ns() - self.t0, **body)
        self.stream.write(jline(e))
        self.stream.flush()
        self.n_events += 1

    def start(self):
        self.emit("STARTING", wake_kind="SYNTHETIC_VIRTUAL_TAPE",
                  matrix_sha256=MATRIX_SHA, r3_bridge_sha256=R3_BRIDGE_SHA,
                  model_host_source_sha256=MODEL_HOST_SHA, rom_sha256=ROM_SHA,
                  mask_sha256=MASK_SHA, prg_sha256=PRG_SHA, scenario=MODEL_SCENARIO,
                  test_refusal=self.inject_refusal, selected_job=self.channel)
        self.show()

    def on_point(self, source_row, worker_alive):
        p = select_row(source_row)
        n = len(self.points)
        need(self.state in ("STARTING", "RUNNING") and worker_alive,
             "NOT_AN_ACTIVE_NATIVE_CAPTURE")
        need(all(type(p[k]) is int for k in
                 ("epoch", "slot", "sequence", "request_tick", "response_tick", "raw")),
             "POINT_INTEGER_FIELDS")
        need(p["epoch"] == 1 and p["slot"] == n and n < COUNT
             and p["job"] == ORDER[n % len(ORDER)], "POINT_WRONG_RUN_OR_SLOT")
        need(0 <= p["request_tick"] < p["response_tick"]
             and (not self.points or p["request_tick"] > self.points[-1]["response_tick"]),
             "POINT_CLOCK")
        need(p["raw_encoding"] in ("RAW8", "RAW10")
             and 0 <= p["raw"] < (256 if p["raw_encoding"] == "RAW8" else 1024)
             and Decimal(p["diagnostic_display"]).is_finite(), "POINT_VALUE")
        self.state = "RUNNING"
        self.emit("POINT", point=p, quality="CONFIRMED_COMPLETE_REPLY",
                  native_worker_alive=True)
        self.points.append(p)
        if p["job"] == self.channel:
            self.selected.append(p)
            self.show()

    def show(self, detail=None, *, redraw=True):
        if self.tty and redraw and self.n_events > 1:
            self.graph_stream.write("\x1b[H\x1b[J")
        labels = {
            "STARTING": "Пуск модели: ожидание полного ответа",
            "RUNNING": "Сеанс идёт: поступают подтверждённые ответы",
            "CLOSED": "Виртуальный сеанс закрыт штатно",
            "UNKNOWN": "Сеанс не подтверждён: текущее значение UNKNOWN",
        }
        lines = ["Workbench R3 · Live Logger · " + self.state,
                 SCOPE, f"FRESH VM · run_id {self.run_id}",
                 labels[self.state],
                 f"Точек канала: {len(self.selected)} | полных ответов: {len(self.points)}"]
        if self.state == "RUNNING" and self.selected:
            p = self.selected[-1]
            lines.append(f"RAW {p['raw']} · по шкале DME31: {p['diagnostic_display']} {p['diagnostic_unit']}")
        lines.extend(plot(self.selected, self.title))
        if detail:
            lines.append(detail)
        self.graph_stream.write("\n".join(lines) + "\n")
        self.graph_stream.flush()

    def good(self, root, capture, capture_csv, worker_sha):
        close = capture["native_close_tick"]
        need(self.state == "RUNNING" and type(close) is int and
             self.points[-1]["response_tick"] < close, "CLOSE_NOT_OBSERVED")
        confirmed = [select_row(r) for r in capture["dme31_status_observations"]]
        need(len(confirmed) == COUNT and confirmed == self.points, "STREAM_DIFFERS_FROM_R3_CAPTURE")
        csv_rows = list(csv.DictReader(io.StringIO(capture_csv.decode("ascii"), newline="")))
        need([{k: r[k] for k in ROW_FIELDS} for r in csv_rows] ==
             [{k: str(p[k]) for k in ROW_FIELDS} for p in self.points], "STREAM_DIFFERS_FROM_R3_CSV")
        csv_tmp = root / ".live.csv.tmp"
        with csv_tmp.open("x", encoding="utf-8", newline="") as out:
            writer = csv.DictWriter(out, CSV_FIELDS, lineterminator="\n")
            writer.writeheader()
            for p in self.points:
                writer.writerow(dict(run_id=self.run_id, source_kind=SOURCE, clock=CLOCK,
                                     quality="CONFIRMED_COMPLETE_REPLY", **p))
        csv_sha = digest(csv_tmp.read_bytes())
        record = self.summary(
            "CLOSED", native_close_tick=close, native_exit_code=0,
            native_close_source="R3_NATIVE_CLOSED_AND_EXIT_0",
            model_worker_sha256=worker_sha, source_diagnostic_csv_sha256=digest(capture_csv),
            virtual_input_tape_sha256=capture["virtual_input_tape_sha256"],
            csv="live.csv", csv_sha256=csv_sha, csv_rows=len(self.points),
        )
        try:
            csv_tmp.replace(root / "live.csv")
            (root / "session.json").write_text(jline(record), encoding="utf-8")
            self.emit("CLOSED", native_close_tick=close, native_exit_code=0,
                      csv_sha256=csv_sha, csv_rows=len(self.points))
        except Exception:
            (root / "live.csv").unlink(missing_ok=True)
            raise
        self.state = "CLOSED"
        self.show(f"CSV: {root / 'live.csv'}")

    def summary(self, status, **kw):
        return dict(schema=SCHEMA, run_id=self.run_id, source_kind=SOURCE,
                    clock=CLOCK, wake_kind="SYNTHETIC_VIRTUAL_TAPE",
                    status=status, matrix_sha256=MATRIX_SHA,
                    original_r3_bridge_sha256=R3_BRIDGE_SHA, rom_sha256=ROM_SHA,
                    mask_sha256=MASK_SHA, prg_sha256=PRG_SHA,
                    scenario=MODEL_SCENARIO, confirmed_points=len(self.points),
                    selected_job=self.channel, graph_points=len(self.selected), **kw)

    def unknown(self, root, code):
        self.state = "UNKNOWN"
        (root / ".live.csv.tmp").unlink(missing_ok=True)
        (root / "live.csv").unlink(missing_ok=True)
        self.emit("UNKNOWN", reason=code, confirmed_prefix=len(self.points),
                  csv_available=False, native_close_tick=None)
        (root / "session.json").write_text(jline(self.summary(
            "UNKNOWN", reason=code, native_close_tick=None, native_exit_code=None,
            current_value=None, csv=None, csv_rows=0)), encoding="utf-8")
        self.show(f"Причина: {code}. История только до отказа; CSV не выгружен.")

def execute(root, raw, log):
    try:
        log.start()
        with tempfile.TemporaryDirectory(prefix="motronic_r3_logger_") as tmp:
            stage = Path(tmp)
            prepare_stage(raw, stage)
            sys.path.insert(0, str(stage))
            import engine_dme31_bridge as r3
            r3.install_probe()
            scales = r3.pins()
            need(tuple(r3.ORDER) == ORDER, "R3_JOB_ORDER")
            worker = stage / "native_stock_worker"
            subprocess.run(["/usr/bin/g++", "-O2", "-std=c++17", "-fwrapv",
                            str(stage / "stock_405_model_host.cpp"), "-o", str(worker)],
                           cwd=stage, env=r3.ENV, timeout=40, check=True)
            worker_sha = digest(worker.read_bytes())
            capture = r3.capture(stage, "run", worker, scales, MODEL_SCENARIO,
                                 fault=log.inject_refusal, count=COUNT, on_point=log.on_point)
            if capture["status"] != "PASS":
                failure = capture["failure"] or {}
                expected_refusal = (log.inject_refusal and capture["status"] == "PASS_FAIL_CLOSED"
                                    and failure["quality"] == "UNKNOWN"
                                    and failure["slot"] == len(log.points) == r3.DROP_SLOT
                                    and capture["native_close_tick"] is None)
                log.unknown(root, "TEST_MISSING_REPLY_TERMINATOR" if expected_refusal
                            else "R3_NATIVE_SESSION_NOT_CONFIRMED")
                return 3 if expected_refusal else 1
            need(not log.inject_refusal, "TEST_UNEXPECTED_SUCCESS")
            r3.positive(capture, COUNT)
            reference = (stage / "run" / "diagnostic.csv").read_bytes()
            log.good(root, capture, reference, worker_sha)
        return 0
    except KeyboardInterrupt:
        log.unknown(root, "OPERATOR_INTERRUPTED")
        return 130
    except (OSError, ValueError, RuntimeError, ArithmeticError, subprocess.SubprocessError) as e:
        log.unknown(root, "R3_LOGGER_OR_SOURCE_ERROR")
        print(f"Подробность: {e}", file=sys.stderr, flush=True)
        return 1

def signal_interrupt(_signum, _frame):
    raise KeyboardInterrupt

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("matrix_zip", type=Path, help="exact Workbench R3 Matrix ZIP")
    ap.add_argument("new_output_directory", type=Path, help="must not already exist")
    ap.add_argument("--channel", choices=CHANNELS, default="rpm")
    ap.add_argument("--test-refusal", action="store_true",
                    help="local test: let pinned R3 discard one simulated incomplete reply")
    args = ap.parse_args()
    signal.signal(signal.SIGTERM, signal_interrupt)
    try:
        raw = read_matrix(args.matrix_zip)
        root = args.new_output_directory.resolve()
        root.mkdir(mode=0o700, exist_ok=False)
    except (OSError, ValueError) as e:
        print(f"Не запущено: {e}", file=sys.stderr)
        return 2
    with (root / "events.jsonl").open("x", encoding="utf-8", newline="\n") as events:
        return execute(root, raw, Logger(events, sys.stdout, args.channel, args.test_refusal))

if __name__ == "__main__":
    raise SystemExit(main())
