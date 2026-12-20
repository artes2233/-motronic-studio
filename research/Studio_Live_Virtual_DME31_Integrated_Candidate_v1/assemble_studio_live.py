#!/usr/bin/env python3
from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile
import json,sys
base=Path(sys.argv[1]);p=Path(__file__).resolve().parent
h=lambda b:sha256(b).hexdigest()
assert h(base.read_bytes())=="55675c67505758a787b93410f42da321336bc126d89dda1bbced74bc39bc10ce"
with ZipFile(base) as z:
 assert z.testzip() is None
 original=z.read("START_RU.html")
 # Copy the complete actual UI, not an independently built archive viewer.
 assert h(original)=="7f4d42286dd76ecaa1139a2d432f56a7779de737b66c8a522da9b3a7025cbc4a"
 a=b'<section id="oneCellEditor" aria-labelledby="oneCellTitle">'
 meta=b'<meta name="m31-diag-mode" content="M31_DIAG_SOURCE_LITERAL">\n'
 panel=(p/"live_factory_panel.html").read_bytes()
 ui=(p/"live_factory.js").read_bytes()
 part=meta+panel+b"<script>\n"+ui+b"</script>\n"
 assert original.count(a)==1 and b"</script" not in ui
 new=original.replace(a,part+a,1)
 assert new.replace(part,b"",1)==original
 (p/"START_RU.html").write_bytes(new)
 (p/"RUN_VIRTUAL_FACTORY.py").write_bytes((p/"server_live.py.in").read_bytes().replace(b"__PUBLISHED_PAGE_PIN__",repr(h(new)).encode(),1))
 print(json.dumps({"existing_STUDIO_ENTRY":h(original),"candidate":h(new),"append_only":True}))
