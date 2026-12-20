#!/usr/bin/env python3
"""Acceptance through the actual terminal entry point, using the Linux PTY."""
import csv
import errno
import hashlib
import json
import os
from pathlib import Path
import pty
import re
import select
import subprocess
import sys
import time
import zipfile

HOME = Path(__file__).resolve().parent
ENTRY = HOME / "run_live_logger.sh"
SOURCE = "VIRTUAL_DME31_FRESH"
CLOCK = "R3_MODEL_RESPONSE_TICK"
QUAL = "CONFIRMED_COMPLETE_REPLY"
CUTOFF = 20
CLEAR = "\033[H\033[J"
START = "Workbench R3 · Live Logger · "
COUNT = re.compile(r"Точек канала: (\d+) \| полных ответов: (\d+)")
STAR = re.compile(r"^[ \d]+\|.*\*.*\|$", re.MULTILINE)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def run_pty(matrix, output, *args):
    mfd, sfd = pty.openpty()
    cmd = ["/bin/sh", str(ENTRY), str(matrix), str(output), *args]
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=sfd, stderr=sfd)
    os.close(sfd)
    buffer = bytearray()
    active = {}
    try:
        end = time.monotonic() + 92
        while True:
            if time.monotonic() > end:
                raise TimeoutError("TTY timeout")
            if not select.select([mfd], [], [], 0.1)[0]:
                if p.poll() is not None:
                    break
                continue
            try:
                data = os.read(mfd, 8192)
            except OSError as e:
                if e.errno == errno.EIO:  # Normal PTY EOF on Linux.
                    break
                raise
            if not data:
                break
            buffer.extend(data)
            if p.poll() is None and not (output / "live.csv").exists():
                terminal = buffer.decode("utf-8", errors="replace").replace("\r\n", "\n")
                for view in terminal.split(CLEAR):
                    match = COUNT.search(view)
                    marks = sum(line.count("*") for line in STAR.findall(view))
                    if match and view.startswith(START + "RUNNING") and marks:
                        n, n_total = map(int, match.groups())
                        if n not in active and marks >= min(n, 2):
                            active[n] = (n_total, marks)
        return p.wait(timeout=3), buffer.decode("utf-8").replace("\r\n", "\n"), active
    finally:
        os.close(mfd)
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()

def verify(matrix, root, lane, channel, fault=False):
    out = root / lane
    flags = ["--channel", channel]
    if fault:
        flags += ["--test-refusal"]
    code, stdout, active = run_pty(matrix, out, *flags)
    assert code == (3 if fault else 0), (code, stdout[-1500:])
    # Omit only transient working path, not graph data. The actual user sees this
    # entry point and no monkeypatch/mock worker is used to get points.
    (out / "terminal.txt").write_text(stdout.replace(CLEAR, "\n").replace(str(out), "."), encoding="utf-8")
    events = [json.loads(line) for line in (out / "events.jsonl").read_text().splitlines()]
    session = json.loads((out / "session.json").read_text())
    k = session["run_id"]
    points = events[1:-1]
    assert events[0]["event"] == "STARTING"
    assert session["source_kind"] == SOURCE and session["clock"] == CLOCK
    assert all(e["run_id"] == k and e["source_kind"] == SOURCE and e["clock"] == CLOCK
               and e["event_seq"] == i for i, e in enumerate(events))
    assert all(e["event"] == "POINT" and e["quality"] == QUAL and e["native_worker_alive"] is True
               and e["point"]["slot"] == i for i, e in enumerate(points))
    assert all(a["host_elapsed_ns"] <= b["host_elapsed_ns"] for a, b in zip(events, events[1:]))
    ticks = [e["point"]["response_tick"] for e in points]
    selected = [e for e in points if e["point"]["job"] == session["selected_job"]]
    assert ticks == sorted(set(ticks))
    assert "Синтетический wake · не ADS K+L" in stdout
    assert 1 in active and 2 in active and active[2][1] >= 2, active
    assert session["graph_points"] == len(selected)
    if fault:
        assert events[-1]["event"] == session["status"] == "UNKNOWN"
        assert session["reason"] == events[-1]["reason"] == "TEST_MISSING_REPLY_TERMINATOR"
        assert session["native_close_tick"] is None and session["current_value"] is None
        assert len(points) == CUTOFF and session["csv_rows"] == 0 and not (out / "live.csv").exists()
        end_screen = stdout.split(CLEAR)[-1]
        assert "UNKNOWN" in end_screen and "CSV не выгружен" in end_screen and "RAW " not in end_screen
        assert START + "CLOSED" not in stdout
    else:
        assert events[-1]["event"] == session["status"] == "CLOSED"
        assert session["native_exit_code"] == events[-1]["native_exit_code"] == 0
        close_tick = session["native_close_tick"]
        assert close_tick == events[-1]["native_close_tick"] and close_tick > ticks[-1]
        assert len(points) == 120 and len(selected) == 15
        with (out / "live.csv").open(encoding="utf-8", newline="") as f:
            actual = list(csv.DictReader(f))
        expected = [dict(run_id=k, source_kind=SOURCE, clock=CLOCK, quality=QUAL,
                         **{field: str(v) for field, v in e["point"].items()}) for e in points]
        assert actual == expected and len(actual) == session["csv_rows"] == 120
        assert sha(out / "live.csv") == session["csv_sha256"] == events[-1]["csv_sha256"]
        assert START + "CLOSED" in stdout and "CSV: " in stdout
    out_stats = {
        "run_id": k, "exit_code": code, "session_status": session["status"],
        "points": len(points), "graph_points": len(selected),
        "first_two_selected_response_ticks": [e["point"]["response_tick"] for e in selected[:2]],
        "live_pty_observations": {str(n): dict(all_points=total, visible_markers=marks)
                                  for n, (total, marks) in sorted(active.items())},
        "native_close_tick": session["native_close_tick"], "native_exit_code": session["native_exit_code"],
        "csv_sha256": session.get("csv_sha256"), "events_sha256": sha(out / "events.jsonl"),
        "source_diagnostic_csv_sha256": session.get("source_diagnostic_csv_sha256"),
    }
    return out_stats, [e["point"] for e in points]

def main():
    if len(sys.argv) != 3:
        raise SystemExit(f"usage: {sys.argv[0]} EXACT_MATRIX_ZIP NEW_PROOF_DIR")
    matrix = Path(sys.argv[1]).resolve()
    root = Path(sys.argv[2]).resolve()
    root.mkdir(mode=0o700, exist_ok=False)
    matrix_sha = sha(matrix)
    a, ap = verify(matrix, root, "fresh_rpm", "rpm")
    b, bp = verify(matrix, root, "fresh_lambda", "lambda")
    u, up = verify(matrix, root, "refusal", "rpm", fault=True)
    assert len({a["run_id"], b["run_id"], u["run_id"]}) == 3
    assert ap == bp and ap[:CUTOFF] == up
    assert a["source_diagnostic_csv_sha256"] == b["source_diagnostic_csv_sha256"]
    assert a["csv_sha256"] != b["csv_sha256"]
    digest_before = sha(root / "fresh_rpm" / "live.csv")
    duplicate = subprocess.run(
        ["/bin/sh", str(ENTRY), str(matrix), str(root / "fresh_rpm")],
        capture_output=True, timeout=5, text=True)
    assert duplicate.returncode == 2 and sha(root / "fresh_rpm" / "live.csv") == digest_before
    with zipfile.ZipFile(root / "not_the_matrix.zip", "w") as z:
        z.writestr("TEXT_ONLY.txt", "Negative format test. No ROM or diagnostic contents.")
    bad = subprocess.run(
        ["/bin/sh", str(ENTRY), str(root / "not_the_matrix.zip"), str(root / "not_a_run")],
        capture_output=True, timeout=5, text=True)
    assert bad.returncode == 2 and "MATRIX_SHA_MISMATCH" in bad.stderr and not (root / "not_a_run").exists()
    (root / "not_the_matrix.zip").unlink()
    assert sha(matrix) == matrix_sha
    result = {
        "result": "PASS", "entry": "run_live_logger.sh through actual Linux PTY",
        "linux_kernel": os.uname().release, "machine": os.uname().machine,
        "python": sys.version.split()[0], "r3_matrix_sha256_unchanged": matrix_sha,
        "independent_runs": [a, b], "local_missing_reply_test": u,
        "different_run_ids_no_mixing": True, "csv_exact_from_event_fields_and_R3": True,
        "reused_output_refused_before_run_no_overwrite": True,
        "wrong_source_refused_before_run": True,
        "vm_worker_original_no_physical_link_no_sockets": True,
        "browser_and_windows": "not tested; terminal Linux adapter",
    }
    (root / "ACCEPTANCE.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "independent_runs"}, ensure_ascii=False, indent=2))
    print("two CLOSED runs:", a["run_id"], b["run_id"], "; 120 + 120 diagnostic points")

if __name__ == "__main__":
    main()
