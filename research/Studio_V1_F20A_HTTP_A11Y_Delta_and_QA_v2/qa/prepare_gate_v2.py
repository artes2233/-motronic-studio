#!/usr/bin/env python3
"""Prepare the old safe unit test on the exact full-page inline UI of the new candidate."""
from argparse import ArgumentParser
from pathlib import Path
from hashlib import sha256
import json,re
p=ArgumentParser(description=__doc__)
for n in ("app","evidence","test","out"):p.add_argument("--"+n,required=True,type=Path)
a=p.parse_args()
src=(a.app/"editor_ui.js").read_bytes()
document=(a.evidence/"START_RU_rendered_by_handler.html").read_bytes()
pinned=json.loads((a.app/"Build_Receipt.json").read_bytes())
h=sha256(src).hexdigest()
ss=re.findall(rb'<script([^>]*)>(.*?)</script>',document,re.S)
if len(ss)!=10 or ss[-1][1].strip()!=src.strip() or h!=pinned["editor_gate_sha256"]:
 raise ValueError("UI/inline byte mismatch")
a.out.mkdir()
for f,b in {"editor_ui.js":src,"panel.html":(a.app/"editor_panel.html").read_bytes(),"test_ui_gate.cjs":a.test.read_bytes(),
 "Source_Revision.json":(json.dumps({"new_editor_js_sha256":h,"entry_sha256":pinned["full_active_entry_sha256"],"entry_inline_exact":True})+"\n").encode()}.items():
 with (a.out/f).open("xb") as q:q.write(b)
