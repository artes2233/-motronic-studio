#!/usr/bin/env python3
"""Check the frozen release against the exact audited installed files and native capture."""
import argparse, hashlib, io, json, re, zipfile
from pathlib import Path
from verify_two_recipe_evidence import archive_material, validate_card
H=lambda b:hashlib.sha256(b).hexdigest()
PINS={"START_RU.html":"a9f335d6a73ac4c245b28b77f3f310e680951e611d16a05628288cb227ae0f52",
      "serve.py":"ec365279727ec0c7459168386306a6c702c2edb9741c42a6386e755cddcaa773",
      "f8ca_lesson.py":"8dba3e61b9d6d744e7afd783ee3d2a32d827a1d3534fa60608b8a17be50d16b7",
      "f20a_lesson.py":"fd916af8d4adbc3caa8de0d7e602e12ebceb046023e3cd16914220939f193bce",
      "observer":"ccdd7761bd94b1a430c5d22aa7ac3ba4156a0273ab73e37d56ba2d9ebcef8416",
      "f8ca_material/f8ca_vm_fixed":"d1e086eacdf974ee1c032e0d2908d95d8449b1e926119367073a33959c93486a",
      "f20a_material/map_qualified":"c8d428dca36c036c26e8546e168f307450a45bbf4de107d5c7f76c398a627cb4",
      "f8ca_material/qualification_receipt.json":"671fb3a28b8c78cf5481bab0d455a28e900835eceedb3f5445a81ac2b614d29d",
      "graph.json":"296d16180130a47c172cd89c6cc1522fb17b07909eebd77ae0e3825467f83d01",
      "capture.zip":"ae9cdb790a0fa9f5779b61302d125ac0c0584087f4989bad3b795e8888bad362",
      "graph_response.json":"4acebf89b3ec232e0368db7f8ee43d5a0dcf1700f7379382a21aea5ce8a4c1cf",
      "request_response.json":"7e63ba0e250327a2b32fd350107c9f00d759f62eb4a78b6dae7857891481709c",
      "launcher_receipt.json":"4fea16039aa1fc933b05829486e5219033f9f8d30124023b140cc2b8020e850c"}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--release",type=Path,required=True);p.add_argument("--m8",type=Path,required=True)
    p.add_argument("--sha",required=True);p.add_argument("--audits",type=Path,required=True);a=p.parse_args()
    b=a.release.read_bytes()
    assert H(b)==a.sha and 0<len(b)<12*1024*1024,"outer final application digest"
    arc=archive_material(a.m8)
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        ns=z.namelist()
        assert len(ns)==len(set(ns)) and z.testzip() is None and not any(n.lower().endswith(".bin") for n in ns)
        notes=[n for n in ns if n in ("SHA256SUMS","SHA256SUMS.txt")]
        assert len(notes)==1
        sums=[(h,n.removeprefix("./")) for h,n in (re.split(r"\s+",x,1) for x in z.read(notes[0]).decode().splitlines())]
        s={n:h for h,n in sums}
        assert len(s)==len(sums) and set(s)==set(ns)-set(notes) and all(H(z.read(n))==h for n,h in s.items())
        actual={}
        for n,h in PINS.items():
            ok=[name for name in ns if (name==n or name.endswith("/"+n)) and s.get(name)==h]
            assert len(ok)==1,(n,ok)
            actual[n]=ok[0]
        # Additional check of the partly independent static archive visible alongside the active recipe.
        html=z.read(actual["START_RU.html"])
        [card]=re.findall(rb"const data=(\{[^\n]+\});\n const fixed=Object\.freeze",html)
        old_panel=validate_card(json.loads(card),arc)
        ours={}
        for name in ("live_evidence_result.json","merged_route_result.json","merged_ui_result.json"):
            path=a.audits/name
            k=H(path.read_bytes())
            ours[name]={"sha256":k,"embedded_exact_copy":[n for n,h in s.items() if n.endswith(".json") and h==k]}
        print(json.dumps({"scope":"frozen delivered application packaging matched to independent tested bytes",
                          "release":a.release.name,"sha256":a.sha,"bytes":len(b),"all_entries_crc":len(ns),
                          "exact_manifest_entries":len(s),"critical_roles":actual,"archived_card":old_panel,
                          "independent_results_embedded":ours},indent=2,sort_keys=True))
if __name__=="__main__":main()
