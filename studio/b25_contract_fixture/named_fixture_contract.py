"""Standalone application-contract lab. No native worker, serial transport or archive input."""
from collections import defaultdict, deque
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, HTTPServer
from secrets import compare_digest, token_hex
import json

PREFIX = "/studio/v1/"
SCOPE = "APP_CONTRACT_STUB_ONLY"
PORT_SOURCE = "P02_IN_MEMORY_FIXTURE"
READER_SOURCE = "NAMED_READER_IN_MEMORY_FIXTURE"
CLOCK = "FIXTURE_MODEL_TICKS"
CLOCK_HZ = 8000000
FIXTURE_TTL = 1000000
LIMITS = {"load_pct": (0, 100), "air_c": (-30, 50)}
CHANNELS = {
    "RPM": ("STATUS_MOTORDREHZAHL", None, 8),
    "IAT": ("STATUS_AN_LUFTTEMPERATUR", "MUX0", 10),
    "ECT": ("STATUS_MOTORTEMPERATUR", "MUX1", 10),
}
UNOBSERVED = {
    "ecu_target_rpm": "UNAVAILABLE",
    "injector_pulse": "NOT_OBSERVED",
    "coil_dwell_and_spark": "NOT_OBSERVED",
}
INITIAL = {"load_pct": 0, "air_c": 20, "pedal_pct": 0,
           "starter_on": False, "ignition_on": True}
CONTEXT = {"run_id", "epoch", "revision"}


def result(status, code=200, sample=None, **more):
    return code, {"status": status, "scope": SCOPE, "native_started": False,
                  "native_ecu": False, "fresh": sample is not None,
                  "sample": sample, **more}


class Clock:
    def __init__(self):
        self.tick = 0

    def advance(self, count):
        self.tick += count
        return self.tick


class P02Fixture:
    """Supplies a distinct receipt only after changing our dedicated in-memory state."""

    def __init__(self, clock):
        self.clock = clock
        self.controls = {}
        self.staged = None
        self.receipt = None
        self.events = []

    def begin(self, run_id, epoch):
        self.clock.tick = 0
        self.controls = dict(INITIAL)
        self.staged = self.receipt = None
        return self._receipt(
            {"run_id": run_id, "epoch": epoch, "revision": 0,
             "input_id": "BASELINE", "field": None, "value": None},
            self.clock.advance(100000),
        )

    def queue(self, spec):
        self.staged = dict(spec)
        self.events.append({"event": "STAGED", **spec})

    def _receipt(self, spec, tick):
        proof = {**spec, "apply_tick": tick, "source": PORT_SOURCE,
                 "clock": CLOCK, "clock_hz": CLOCK_HZ,
                 "controls": dict(self.controls)}
        self.events.append({"event": "FIXTURE_APPLIED", **deepcopy(proof)})
        return proof

    def advance_fixture(self):
        """Test driver only. There is no HTTP route to submit a receipt."""
        if self.staged is None:
            raise ValueError("nothing staged")
        s = self.staged
        self.staged = None
        self.controls[s["field"]] = s["value"]
        self.receipt = self._receipt(s, self.clock.advance(100000))
        return deepcopy(self.receipt)

    def read_receipt(self):
        value, self.receipt = self.receipt, None
        return value

    def close(self):
        self.staged = self.receipt = None


class NamedReaderFixture:
    """A test-owned queue for independent named application observations."""

    def __init__(self, clock):
        self.clock = clock
        self.issued = {}
        self.queues = defaultdict(deque)
        self.events = []
        self.serial = 0

    def reset(self):
        self.issued.clear()
        self.queues.clear()

    def request(self, applied, channel):
        name, mux, width = CHANNELS[channel]
        request_id = token_hex(12)
        lower = self.clock.advance(10000)
        r = {
            "run_id": applied["run_id"], "epoch": applied["epoch"],
            "revision": applied["revision"], "input_id": applied["input_id"],
            "apply_tick": applied["apply_tick"], "request_id": request_id,
            "channel": channel, "name": name, "mux": mux, "width": width,
            "clock": CLOCK, "clock_hz": CLOCK_HZ,
            "request_lower_tick": lower, "request_upper_tick": lower + 10,
        }
        self.issued[request_id] = r
        self.events.append({"event": "NAMED_FIXTURE_REQUEST", **r})
        return dict(r)

    def emit_scripted(self, request_id, raw, /, **overrides):
        """Seed a named record from the QA plan, never from values in the model."""
        self.serial += 1
        row = {**self.issued[request_id], "source": READER_SOURCE,
               "reply_id": "fixture-%04d" % self.serial,
               "raw": raw, "complete": True,
               "reply_tick": self.clock.advance(1000)}
        row.update(overrides)
        self.queues[request_id].append(row)
        self.events.append({"event": "SCRIPTED_NAMED_REPLY", **row})
        return dict(row)

    def read_reply(self, request_id):
        q = self.queues[request_id]
        return q.popleft() if q else None

    def retire(self, request_id):
        self.issued.pop(request_id, None)
        self.queues.pop(request_id, None)


def qualify_named_reply(r, q, applied, tick):
    if r.get("source") != READER_SOURCE:
        return "SOURCE_NOT_NAMED_FIXTURE", None
    for k in ("run_id", "epoch", "revision", "input_id", "request_id"):
        if type(r.get(k)) is not type(q[k]) or r[k] != q[k]:
            return "FOREIGN_" + k.upper(), None
    if r.get("complete") is not True or type(r.get("raw")) is not int:
        return "INCOMPLETE_REPLY", None
    for k in ("channel", "name", "mux", "width"):
        if type(r.get(k)) is not type(q[k]) or r[k] != q[k]:
            return "CHANNEL_MISMATCH", None
    for k in ("clock", "clock_hz", "apply_tick", "request_lower_tick", "request_upper_tick"):
        if type(r.get(k)) is not type(q[k]) or r[k] != q[k]:
            return "TICK_OR_CLOCK_MISMATCH", None
    if not (type(r.get("reply_tick")) is int and
            applied["apply_tick"] < q["request_lower_tick"]
            <= q["request_upper_tick"] < r["reply_tick"] <= tick):
        return "UNPROVEN_ORDER", None
    if tick - r["reply_tick"] > FIXTURE_TTL:
        return "EXPIRED_REPLY", None
    if not (0 <= r["raw"] < (1 << q["width"])):
        return "RAW_OUT_OF_RANGE", None
    if not isinstance(r.get("reply_id"), str) or not r["reply_id"]:
        return "MISSING_REPLY_ID", None
    v = {**q, "reply_id": r["reply_id"], "reply_tick": r["reply_tick"],
         "source": READER_SOURCE, "native_ecu": False, "complete": True,
         "raw": r["raw"], "controls": dict(applied["controls"]),
         "display": 40 * r["raw"] if q["channel"] == "RPM" else r["raw"],
         "unit": "об/мин (тестовая шкала 40×RAW)" if q["channel"] == "RPM" else "RAW10"}
    return None, v


class Application:
    def __init__(self, plant, reader, clock):
        self.plant, self.reader, self.clock = plant, reader, clock
        self.run_id = None
        self.epoch = 0
        self.closed = True
        self.applied = self.pending = None
        self.requests = {}
        self.channels_in_flight = {}
        self.consumed = set()

    def meta(self):
        return {"run_id": self.run_id, "epoch": self.epoch,
                "revision": self.applied["revision"] if self.applied else None}

    def reset_requests(self):
        self.requests.clear()
        self.channels_in_flight.clear()
        self.reader.reset()

    def handle(self, route, body):
        fields = {
            "open": {"profile"},
            "input": CONTEXT | {"field", "value"},
            "applied": CONTEXT,
            "request": CONTEXT | {"channel"},
            "next": CONTEXT | {"request_id"},
            "state": CONTEXT,
            "close": CONTEXT,
        }
        if route not in fields:
            return result("UNKNOWN_ROUTE", 404)
        if type(body) is not dict or set(body) != fields[route]:
            return result("INVALID_FIELDS", 400)

        if route == "open":
            if body["profile"] == "native":
                return result("BLOCKED_NATIVE_PROFILE", 409,
                              run_id=None, profile_confirmed=False,
                              reason="NO_COMMON_QUALIFIED_B25_PROFILE",
                              availability=UNOBSERVED)
            if body["profile"] != "contract_stub":
                return result("UNKNOWN_PROFILE", 400)
            if not self.closed:
                return result("SESSION_ALREADY_OPEN", 409)
            self.run_id = token_hex(16)
            self.epoch += 1
            self.closed = False
            self.pending = None
            self.consumed.clear()
            self.reset_requests()
            self.applied = self.plant.begin(self.run_id, self.epoch)
            return result("OPENED_FIXTURE", 201, **self.meta(), availability=UNOBSERVED,
                          baseline_apply=deepcopy(self.applied))

        if self.run_id is None or body["run_id"] != self.run_id:
            return result("FOREIGN_RUN", 409)
        if type(body["epoch"]) is not int or body["epoch"] != self.epoch:
            return result("FOREIGN_EPOCH", 409)
        if self.closed:
            return result("NO_FRESH" if route in ("next","request") else "CLOSED",
                          **self.meta(), availability=UNOBSERVED)
        if type(body["revision"]) is not int:
            return result("INVALID_REVISION", 400)
        if route == "applied":
            if self.pending is None or body["revision"] != self.pending["revision"]:
                return result("NO_MATCHING_PENDING", 409)
            candidate = self.plant.read_receipt()
            if candidate is None:
                return result("WAITING_FOR_APPLIED", 202, **self.meta())
            expected = dict(self.applied["controls"])
            expected[self.pending["field"]] = self.pending["value"]
            if (candidate.get("source") != PORT_SOURCE
                or candidate.get("clock") != CLOCK or candidate.get("clock_hz") != CLOCK_HZ
                or any(type(candidate.get(k)) is not type(v) or candidate[k] != v
                       for k, v in self.pending.items())
                or candidate.get("controls") != expected
                or type(candidate.get("apply_tick")) is not int
                or not self.applied["apply_tick"] < candidate["apply_tick"] <= self.clock.tick):
                return result("UNQUALIFIED_APPLY", 409)
            self.applied = candidate
            self.pending = None
            return result("FIXTURE_APPLIED", **self.meta(), receipt=deepcopy(candidate))

        if body["revision"] != self.applied["revision"]:
            return result("STALE_REVISION", 409)
        if route == "state":
            return result("WAITING_FOR_APPLIED" if self.pending else "OPEN_FIXTURE",
                          **self.meta(), availability=UNOBSERVED)
        if route == "close":
            self.closed = True
            self.pending = None
            self.consumed.clear()
            self.reset_requests()
            self.plant.close()
            return result("CLOSED", **self.meta(), availability=UNOBSERVED)
        if self.pending is not None:
            return result("WAITING_FOR_APPLIED", 409)
        if route == "input":
            field, v = body["field"], body["value"]
            if type(field) is not str or field not in LIMITS or type(v) is not int:
                return result("INVALID_CONTROL", 400)
            lo, hi = LIMITS[field]
            if not lo <= v <= hi:
                return result("OUT_OF_RANGE", 400)
            if self.applied["controls"][field] == v:
                return result("UNCHANGED_CONTROL", 409)
            self.reset_requests()
            spec = {**self.meta(), "revision": self.applied["revision"] + 1,
                    "field": field, "value": v, "input_id": token_hex(12)}
            self.pending = spec
            self.plant.queue(spec)
            return result("STAGED", 202, **spec, applied=False)

        if route == "request":
            channel = body["channel"]
            if type(channel) is not str or channel not in CHANNELS:
                return result("UNAVAILABLE", 404, availability=UNOBSERVED)
            if channel in self.channels_in_flight:
                return result("REQUEST_PENDING", 409)
            q = self.reader.request(self.applied, channel)
            self.requests[q["request_id"]] = q
            self.channels_in_flight[channel] = q["request_id"]
            return result("REQUESTED_FIXTURE", 202, request=q)

        rid = body["request_id"]
        if type(rid) is not str or rid not in self.requests:
            return result("NO_FRESH", **self.meta())
        q = self.requests[rid]
        r = self.reader.read_reply(rid)
        if r is None:
            return result("NO_FRESH", **self.meta())
        error, s = qualify_named_reply(r, q, self.applied, self.clock.tick)
        if error is not None or r.get("reply_id") in self.consumed:
            return result("REPLY_REJECTED", 409, reason=error or "REPLAYED_REPLY")
        self.consumed.add(r["reply_id"])
        del self.requests[rid]
        del self.channels_in_flight[q["channel"]]
        self.reader.retire(rid)
        return result("FRESH_FIXTURE_REPLY", sample=s)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def do_POST(self):
        key = self.headers.get("X-Studio-Key", "")
        if (self.client_address[0] != "127.0.0.1" or
            self.headers.get("Host") != "127.0.0.1:%s" % self.server.server_port or
            not compare_digest(key, self.server.key)):
            code, reply = result("LOCAL_ONLY", 403)
        elif not self.path.startswith(PREFIX):
            code, reply = result("UNKNOWN_ROUTE", 404)
        else:
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if not 1 <= n <= 2048:
                    raise ValueError("body length")
                req = json.loads(self.rfile.read(n))
            except (OSError, ValueError):
                code, reply = result("BAD_JSON", 400)
            else:
                code, reply = self.server.app.handle(self.path[len(PREFIX):], req)
        b = json.dumps(reply, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


def loopback(app):
    srv = HTTPServer(("127.0.0.1", 0), Handler)
    srv.app, srv.key = app, token_hex(24)
    return srv

