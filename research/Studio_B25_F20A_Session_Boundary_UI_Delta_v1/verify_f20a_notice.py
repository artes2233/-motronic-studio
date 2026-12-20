#!/usr/bin/env python3
"""Verify the exact B25 presentation candidate, with no runtime/guest loaded."""
import argparse
import ast
from contextlib import contextmanager
import hashlib
from html.parser import HTMLParser
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import socket
from socketserver import TCPServer
import sys
import tempfile
import threading
import zipfile

HERE = Path(__file__).resolve().parent
PIN = {
    "warm_zip": "b934580c35a636a925f6fcec501577702b292c6783ad3871c2ec7fceb82c664e",
    "registration": "880f8e55fa43374f5ccde264f109a862bb50832d0d3d43088932b98dbafdffce",
    "aba_studio.py": "4e442189952795f7fe06ee5bc31bfc5eb522554f10bdf7723d1a4f2785d8f430",
    "aba_runtime_guard.py": "153f34f295879f8f72342493380a54aeda0a133cda5ac6d7e0c481550a8eb4b0",
    "aba_panel.html": "247d087109c85012a95c1514fa7f735541f90d5824fa2825f3cb867eacff1aba",
    "aba_panel.js": "15e1a4db9045238473dd84f281d04f4c0ae0f271d934cf13a6fbc06e5d6382ee",
}
EDIT = """<section id="aba-f20a" aria-labelledby="aba-f20a-title">
<h2 id="aba-f20a-title">Калибровка F20A</h2>
<p><strong>В этом живом сеансе недоступна.</strong> Педаль и штатные показания оборотов и ДПДЗ работают отдельно. Прочитать ячейку, применить правку и восстановить её в этом сеансе нельзя.</p>
</section>
""".encode()
ANCHOR = b'<p role="status" id="aba-phase">'
PLACEHOLDER = b"__M31_ABA_PRIVATE_KEY__"

def check(flag, detail):
    if not flag:
        raise AssertionError(detail)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def presentation_patch(base):
    check(base.count(ANCHOR) == 1 and EDIT not in base, "wrong page splice point")
    return base.replace(ANCHOR, EDIT + ANCHOR, 1)

class Inspect(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.tags = []
        self.feed(html.decode("utf-8", "strict"))
        self.close()

    def handle_starttag(self, name, attrs):
        self.tags.append((name, dict(attrs)))

def audit(event, args):
    # No worker/child, device, executable source, external connection or DNS.
    if event.startswith(("subprocess.", "ctypes.")) or event in {
        "os.exec", "os.fork", "os.posix_spawn", "os.system", "os.popen",
        "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "socket.getnameinfo",
    }:
        raise PermissionError("presentation QA may not launch a process or resolve a host")
    if event == "socket.__new__" and args[1] != socket.AF_INET:
        raise PermissionError("presentation QA accepts IPv4 loopback only")
    if event in ("socket.bind", "socket.connect"):
        addr = args[1]
        if not (type(addr) is tuple and len(addr) == 2 and addr[0] == "127.0.0.1"):
            raise PermissionError("presentation QA is loopback only")
    if event == "open" and isinstance(args[0], (str, bytes)):
        path = args[0].decode() if isinstance(args[0], bytes) else args[0]
        if path.startswith(("/dev/", "/sys/", "/proc/")):
            raise PermissionError("presentation QA may not access devices")

def handler_from_exact_source(source, guard, folder):
    """Only source-pinned HTTP presentation and digest helpers are selected."""
    base = ast.parse(source)
    digest = ast.parse(guard)
    constants = {"ROOT", "START", "ACTION", "STATUS", "SCRIPT"}
    helpers = {"require", "sha", "j", "pinned"}
    defs = [n for n in digest.body if isinstance(n, ast.FunctionDef) and n.name in helpers]
    defs += [n for n in base.body if isinstance(n, ast.Assign) and len(n.targets) == 1
             and isinstance(n.targets[0], ast.Name) and n.targets[0].id in constants]
    defs += [n for n in base.body if isinstance(n, ast.ClassDef) and n.name == "Handler"]
    check(len(defs) == 10, "unexpected candidate source slice")
    ns = dict(BaseHTTPRequestHandler=BaseHTTPRequestHandler, BASE=folder,
              secrets=secrets, hashlib=hashlib, json=json)
    exec(compile(ast.Module(defs, type_ignores=[]), "exact-read-only-HTTP-handler", "exec"), ns)
    return ns["Handler"], ns["ROOT"], ns["SCRIPT"]

class SessionOnlyForPresentation:
    def __init__(self, pins):
        self.token = secrets.token_urlsafe(32)
        self.m = {"application": pins}
        self.fresh_or_mutating_calls = 0
    def start(self, *_):
        self.fresh_or_mutating_calls += 1
        raise AssertionError("a view-only test attempted start")
    action = start

class NumericLoopbackServer(ThreadingHTTPServer):
    def server_bind(self):
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address

class NumericLoopbackClient(HTTPConnection):
    def connect(self):
        check(self.host == "127.0.0.1", "not the localhost test server")
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect((self.host, self.port))

@contextmanager
def local_http(Handler, session):
    with NumericLoopbackServer(("127.0.0.1", 0), Handler) as server:
        server.session = session
        server.origin = "127.0.0.1:" + str(server.server_port)
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        def request(method, url):
            with_context = NumericLoopbackClient("127.0.0.1", server.server_port, timeout=3)
            try:
                headers = {}
                data = None
                if method == "POST":
                    headers = {"X-ABA-Key": session.token, "Origin": "http://" + server.origin,
                               "Sec-Fetch-Site": "same-origin", "Content-Type": "application/json"}
                    data = b"{}"
                with_context.request(method, url, body=data, headers=headers)
                response = with_context.getresponse()
                return response.status, response.read(), dict(response.getheaders())
            finally:
                with_context.close()
        try:
            yield request
        finally:
            server.shutdown()
            t.join(timeout=3)
            check(not t.is_alive(), "presentation listener did not stop")

def run(warm, candidate):
    sys.addaudithook(audit)
    got = warm.read_bytes()
    check(sha(got) == PIN["warm_zip"], "wrong baseline archive")
    with zipfile.ZipFile(warm) as z:
        check(z.testzip() is None, "baseline archive failed CRC")
        baseline = {n: z.read(n) for n in ("aba_panel.html", "aba_panel.js",
                    "aba_studio.py", "aba_runtime_guard.py", "ABA_RUNTIME_REGISTRATION.json")}
        check(all(sha(baseline[n]) == PIN.get(n, PIN["registration"]) for n in baseline),
              "wrong exact baseline member")
        oldreg = json.loads(baseline["ABA_RUNTIME_REGISTRATION.json"])
        check(all(sha(z.read(n)) == pick for n, pick in oldreg["application"].items()),
              "old registration application member differs")

    selected = lambda n: (candidate / n).read_bytes()
    page = selected("aba_panel.html")
    script = selected("aba_panel.js")
    spec = json.loads(selected("Candidate_UI_Pins.json"))
    check(spec == {"schema": "m31.warm_aba.presentation_candidate.v1",
                   "base_source_zip_sha256": PIN["warm_zip"],
                   "base_runtime_registration_sha256": PIN["registration"],
                   "presentations": {"aba_panel.html": sha(page), "aba_panel.js": sha(script)},
                   "runtime_registration_changed": False, "runtime_authorization": "NOT_INCLUDED"},
          "not a separate presentation-only pin descriptor")
    checks = {}
    def done(key, status):
        check(status, key)
        checks[key] = "PASS"
    done("one_reversible_page_splice", page == presentation_patch(baseline["aba_panel.html"])
         and page.replace(EDIT, b"", 1) == baseline["aba_panel.html"])
    done("script_byte_identical", script == baseline["aba_panel.js"])
    controls = lambda b: [(n, v) for n, v in Inspect(b).tags if n in ("script","button","input","select","form","a")]
    done("no_new_control_or_link_and_original_keys_preserved",
         controls(page) == controls(baseline["aba_panel.html"]) and page.count(PLACEHOLDER) == 1)
    areas = [(n, v) for n, v in Inspect(page).tags if v.get("id", "").startswith("aba-f20a")]
    done("accessible_read_only_notice", areas == [
         ("section", {"id":"aba-f20a","aria-labelledby":"aba-f20a-title"}),
         ("h2", {"id":"aba-f20a-title"})])
    routes = ("/api/f20a-edit/read", "/api/f20a-edit/apply", "/api/f20a-edit/restore",
              "/api/mvp03/f20a-lesson/run")
    all_status = {}
    for mode, b in (("BASELINE", baseline["aba_panel.html"]), ("CANDIDATE", page)):
        with tempfile.TemporaryDirectory(prefix="m31-f20a-ui-view-only-") as t:
            folder = Path(t)
            (folder / "aba_panel.html").write_bytes(b)
            (folder / "aba_panel.js").write_bytes(script)
            Handler, root, script_path = handler_from_exact_source(baseline["aba_studio.py"],
                                                                  baseline["aba_runtime_guard.py"], folder)
            session = SessionOnlyForPresentation({"aba_panel.html": sha(b), "aba_panel.js": sha(script)})
            if mode == "CANDIDATE":
                pin_asset = Handler.do_GET.__globals__["pinned"]
                try:
                    pin_asset(folder / "aba_panel.html", PIN["aba_panel.html"])
                except ValueError as exc:
                    done("old_runtime_page_pin_still_rejects_candidate", str(exc)=="SOURCE_WRONG_DIGEST:aba_panel.html")
                else:
                    raise AssertionError("old runtime pin accepted the modified page")
            with local_http(Handler, session) as request:
                code, html, headers = request("GET", root)
                done(mode+"_exact_live_page_route", code == 200
                     and headers["Content-Type"] == "text/html; charset=utf-8"
                     and "form-action 'none'" in headers["Content-Security-Policy"]
                     and html == b.replace(PLACEHOLDER, session.token.encode()))
                done(mode+"_local_js_route", request("GET", script_path)[:2] == (200, script))
                done(mode+("_new_notice_present" if mode=="CANDIDATE" else "_old_notice_absent"),
                     (EDIT in html) == (mode == "CANDIDATE"))
                all_status[mode] = {}
                for route in routes:
                    status, resp, _ = request("POST", route)
                    check(status == 404 and json.loads(resp) == {"error":"NO_ROUTE_NO_FALLBACK"},
                          "reviewed exact ABA handler admitted a non-ABA route")
                    all_status[mode][route] = status
            done(mode+"_no_runtime_or_mutating_entry", session.fresh_or_mutating_calls == 0)
    done("all_legacy_calibration_routes_remain_outside_accepted_entry", all_status["BASELINE"] == all_status["CANDIDATE"])
    return {"status":"PASS_PRESENTATION_ONLY", "checks":checks, "count":len(checks),
            "entry":"/m31-engine-aba/", "live_runtime_started":False, "native_started":False,
            "engine_transcript_used_as_live":False, "application_memory_backend_loaded":False,
            "ordinary_GUI":"NOT_RUN", "http":"actual loopback, exact source slice, no live session",
            "http_requests":len(all_status) * (2 + len(routes)), "denied_calibration_routes":all_status,
            "sources":PIN, "candidate_ui_sha256":sha(page)}

if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--warm-source", required=True, type=Path)
    args.add_argument("--candidate", default=HERE, type=Path)
    parsed = args.parse_args()
    print(json.dumps(run(parsed.warm_source, parsed.candidate),
                     ensure_ascii=False, indent=2, sort_keys=True))
