#!/usr/bin/env python3
"""Extract the already-accepted Node gate test from exact bytes, not a native runner."""
import argparse
from hashlib import sha256
from zipfile import ZipFile
from pathlib import Path
import json, re
p=argparse.ArgumentParser()
for n in ("app","evidence","candidate","output"):p.add_argument("--"+n,required=True,type=Path)
p.add_argument("--seal",action="store_true")
a=p.parse_args()
def h(b):return sha256(b).hexdigest()
pins=json.loads((a.app/"Build_Receipt.json").read_bytes())
gate=(a.app/"editor_ui.js").read_bytes()
assert h(a.candidate.read_bytes())==pins["lineage"]["candidate_zip"]
assert h(gate)==pins["editor_gate_sha256"]
served=(a.evidence/"START_RU_rendered_by_handler.html").read_bytes()
scripts=list(re.finditer(rb'<script[^>]*>([\s\S]*?)</script>',served))
assert scripts[-1][1].strip()==gate.strip()
if a.seal:
    q=json.loads((a.output/"UI_Gate_Regression.json").read_bytes())
    assert q["passed"]==14 and q["patch_pins"]["new_editor_js_sha256"]==h(gate)
    q["integrated_script_sha256"]=h(gate)
    q["exact_integrated_entry_sha256"]=h((a.app/"START_RU.html").read_bytes())
    q["tested_gate_matches_full_entry_script"]=True
    (a.evidence/"Integrated_Gate_Regression.json").write_text(json.dumps(q,indent=2)+"\n")
else:
    a.output.mkdir(exist_ok=False)
    with ZipFile(a.candidate) as z:
        assert z.testzip() is None
        for n in ("test_ui_gate.cjs","Source_Revision.json","editor_ui.js","panel.html"):
            x=z.read(n)
            if n=="editor_ui.js":assert x==gate
            if n=="panel.html":assert x==(a.app/"editor_panel.html").read_bytes()
            (a.output/n).write_bytes(x)
