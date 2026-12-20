#!/usr/bin/env python3
"""Local, independent software Plant. No native worker or ECU transport."""
import argparse
from dataclasses import dataclass, replace
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import secrets
from socketserver import TCPServer
import sys
import threading
import time

BASE = Path(__file__).resolve().parent
SCOPE = "HOST_PLANT_MODEL_ONLY"
HERTZ = 8_000_000
STEP_TICKS = 2_000_000
STEP_S = STEP_TICKS / HERTZ
MAX_SLOTS = 4 * 180
STALE_NS = 1_250_000_000
RANGES = {"load_pct": (0, 100), "air_c": (-30, 50)}
PINS = {
    "plant_core.py": "2a7933e3b2e88a492bf4059aa963b7729d33a0a15aa3c723ef484dd78c1e1cfe",
    "engine_physics.py": "4e99909f7adb90b305fbcc6de963439c8bc7df7b49d828e93d1b7d7c24299532",
    "normal_dme31.json": "6102fbb19cba1ba0f39b322be2bfe02df7bcf03991f4a5a1cd74b6f547569cdf",
}

def need(ok, code):
    if not ok:
        raise ValueError(code)

def plain_json(data):
    def only_one(pairs):
        result = {}
        for name, value in pairs:
            need(name not in result, "DUPLICATE_JSON_KEY")
            result[name] = value
        return result
    return json.loads(data, object_pairs_hook=only_one)

def boot_math():
    # Load only the explicitly packaged Python math and NTC table.
    for name, pin in PINS.items():
        p = BASE / name
        need(p.is_file() and not p.is_symlink(), "MISSING_MODEL_PART")
        need(hashlib.sha256(p.read_bytes()).hexdigest() == pin, "MODEL_PART_WRONG_DIGEST")
    if str(BASE) not in sys.path:
        sys.path.insert(0, str(BASE))
    from plant_core import R3PlantMath, LEAD
    return R3PlantMath, LEAD

@dataclass(frozen=True)
class Knobs:
    load_pct: int = 0
    air_c: int = 20
    def public(self):
        return {"load_pct": self.load_pct, "air_c": self.air_c,
                "throttle_pct": 0, "starter_on": False, "ignition_on": True}

class Session:
    def __init__(self, math, lead):
        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        self.thread = None
        self.stage0 = type("StandaloneWarmPlant", (math,), {"phase": self.phase})
        self.lead = lead
        self.phase_name = "READY"
        self.token = secrets.token_urlsafe(32)
        self.run_id = None
        self.knobs = Knobs()
        self.sample = None
        self.pending = None
        self.rev = 0
        self.last_apply = None
        self.slot = -1
        self.learner = None

    def phase(self, _slot):
        return ("LIVE_HOST_KNOBS", 0, self.knobs.load_pct, self.knobs.air_c, False)

    def clear(self, terminal):
        self.phase_name = terminal
        self.sample = self.pending = None
        self.stop_event.set()

    def fresh(self):
        return (self.phase_name == "ACTIVE" and self.sample is not None
                and time.monotonic_ns() - self.sample["observed_monotonic_ns"] <= STALE_NS)

    def snapshot(self):
        with self.lock:
            fresh = self.fresh()
            return {"source": SCOPE, "run_id": self.run_id, "phase": self.phase_name,
                    "present_rev": self.rev, "queued": self.pending is not None,
                    "fresh": fresh, "sample": self.sample if fresh else None,
                    "native_ecu": False}

    def start(self, body):
        with self.lock:
            need(body == {"scope": SCOPE} and self.phase_name == "READY", "ONE_FRESH_MODEL_SESSION")
            self.run_id = secrets.token_hex(16)
            self.learner = self.stage0(False, "idle")
            self.phase_name = "ACTIVE"
            self.thread = threading.Thread(target=self.drive, name="m50-model-only", daemon=True)
            self.thread.start()
            return self.snapshot()

    def accept(self, body):
        with self.lock:
            need(type(body) is dict and set(body) == {"run_id", "field", "value", "seen_rev"},
                 "TYPED_MODEL_INPUT_ONLY")
            need(self.fresh() and body["run_id"] == self.run_id and self.pending is None,
                 "NO_CURRENT_MODEL_WINDOW")
            f, v, rev = body["field"], body["value"], body["seen_rev"]
            need(type(rev) is int and rev == self.rev, "NOT_CURRENT_MODEL_REVISION")
            need(type(f) is str and f in RANGES and type(v) is int and RANGES[f][0] <= v <= RANGES[f][1],
                 "MODEL_INPUT_RANGE_OR_FIELD")
            need(v != getattr(self.knobs, f), "MODEL_INPUT_NO_CHANGE")
            self.pending = {"run_id": self.run_id, "sequence": self.rev + 1, "field": f, "value": v,
                            "apply_model_tick": (self.slot + 1) * STEP_TICKS,
                            "accepted_monotonic_ns": time.monotonic_ns()}
            return {**self.pending, "source": SCOPE, "status": "QUEUED", "applied": False}

    def stop(self, body):
        with self.lock:
            need(type(body) is dict and set(body) == {"run_id"} and body["run_id"] == self.run_id
                 and self.phase_name == "ACTIVE", "NO_CURRENT_MODEL_SESSION")
            self.clear("CLOSED")
            return self.snapshot()

    def step(self):
        with self.lock:
            if self.phase_name != "ACTIVE":
                return False
            self.slot += 1
            if self.slot >= MAX_SLOTS:
                self.clear("CLOSED_LIMIT")
                return False
            t = self.slot * STEP_TICKS
            if self.pending:
                x = self.pending
                need(x["apply_model_tick"] == t and x["sequence"] == self.rev + 1,
                     "WRONG_APPLIED_MODEL_COORDINATE")
                self.knobs = replace(self.knobs, **{x["field"]: x["value"]})
                self.rev = x["sequence"]
                self.last_apply = {**x, "applied_monotonic_ns": time.monotonic_ns()}
                self.pending = None
            # Exact baseline R3 integration: 25 math steps of .01 s per model slot.
            model = self.learner.advance(self.slot, t + self.lead)
            raw = model["raw_virtual_analog_inputs"]
            state = self.learner.engine.s
            need(model["scheduled_model_input_tick"] == t and model["feedback"] is None
                 and model["model_controls"] == {"throttle_percent": 0,
                     "load_percent": self.knobs.load_pct,
                     "intake_ambient_model_c": self.knobs.air_c, "starter": False},
                 "EXACT_HOST_INPUT_DID_NOT_REACH_PLANT")
            self.sample = {"source": SCOPE, "run_id": self.run_id, "slot": self.slot,
                           "model_input_tick": t, "model_sample_tick": t + STEP_TICKS,
                           "model_tick_hz": HERTZ, "input_rev": self.rev, "controls": self.knobs.public(),
                           "last_apply": self.last_apply,
                           "observed_monotonic_ns": time.monotonic_ns(),
                           "readings": {"engine_rpm_model": round(state.rpm, 3),
                                        "intake_air_model_c": state.ambient_c,
                                        "intake_mux0_raw10": raw["MUX0"],
                                        "coolant_model_c": round(state.ect_c, 3),
                                        "coolant_mux1_raw10": raw["MUX1"],
                                        "throttle_adc2_raw10": raw["ADC2"],
                                        "running_model": state.running},
                           "native_ecu": False}
            return True

    def drive(self):
        try:
            while not self.stop_event.wait(STEP_S):
                if not self.step():
                    return
        except (ValueError, ArithmeticError, KeyError, TypeError):
            with self.lock:
                self.clear("HOLD")

class NumericServer(ThreadingHTTPServer):
    def server_bind(self):
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address

class HTTP(BaseHTTPRequestHandler):
    def log_message(self, *_):
        return
    def one(self, name):
        v = self.headers.get_all(name, [])
        return v[0] if len(v) == 1 else None
    def local(self):
        return self.client_address[0] == "127.0.0.1" and self.one("Host") == self.server.origin
    def key(self):
        k = self.one("X-Plant-Key")
        return type(k) is str and k.isascii() and secrets.compare_digest(k, self.server.session.token)
    def send_data(self, status, data, mime="application/json; charset=utf-8"):
        b = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False, allow_nan=False,
                                     sort_keys=True, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; connect-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(b)
    def do_GET(self):
        if not self.local():
            return self.send_data(403, {"error": "NUMERIC_LOOPBACK_ONLY"})
        s = self.server.session
        if self.path == "/":
            page = (BASE / "START_RU.html").read_bytes()
            mark = b"__M31_MODEL_TOKEN__"
            need(page.count(mark) == 1, "MODEL_TOKEN_SLOT")
            return self.send_data(200, page.replace(mark, s.token.encode("ascii")), "text/html; charset=utf-8")
        if self.path == "/plant_ui.js":
            return self.send_data(200, (BASE / "plant_ui.js").read_bytes(), "text/javascript; charset=utf-8")
        if self.path == "/app/plant/status" and self.key():
            return self.send_data(200, s.snapshot())
        return self.send_data(404, {"error": "ONLY_HOST_PLANT"})
    def do_POST(self):
        s = self.server.session
        routes = {"/app/plant/start": s.start, "/app/plant/model-input": s.accept, "/app/plant/close": s.stop}
        if self.path not in routes:
            return self.send_data(404, {"error": "ONLY_HOST_PLANT"})
        if not self.local() or not self.key() or self.one("Origin") != "http://" + self.server.origin or self.one("Sec-Fetch-Site") != "same-origin":
            return self.send_data(403, {"error": "LOCAL_ORIGIN_AND_KEY_REQUIRED"})
        length = self.one("Content-Length")
        if self.headers.get_all("Transfer-Encoding") or self.one("Content-Type") != "application/json" or not \
           isinstance(length, str) or not re.fullmatch("[1-9][0-9]{0,2}", length) or int(length) > 512:
            return self.send_data(400, {"error": "BOUNDED_TYPED_MODEL_JSON_REQUIRED"})
        try:
            body = plain_json(self.rfile.read(int(length)))
            return self.send_data(200, routes[self.path](body))
        except (ValueError, UnicodeError, TypeError, KeyError) as exc:
            return self.send_data(409, {"error": str(exc)})

def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--port", type=int, default=0, help="fixed localhost port or zero for a free port")
    o = arg.parse_args()
    need(0 <= o.port <= 65535, "PORT_OUT_OF_RANGE")
    with NumericServer(("127.0.0.1", o.port), HTTP) as h:
        h.origin = "127.0.0.1:" + str(h.server_port)
        h.session = Session(*boot_math())
        print(json.dumps({"entry": "http://" + h.origin + "/", "source": SCOPE,
                          "native_ecu": False, "native_started": False}), flush=True)
        try:
            h.serve_forever(poll_interval=.2)
        except KeyboardInterrupt:
            with h.session.lock:
                h.session.clear("CLOSED")

if __name__ == "__main__":
    main()
