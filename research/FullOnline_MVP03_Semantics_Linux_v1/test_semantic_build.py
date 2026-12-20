"""Provenance and exact-patch tests for the one existing Full Online UI."""
import argparse
import json
import re
import unittest
from pathlib import Path

import build_fullonline_semantics as B
from semantic_loader import check_catalog, EvidenceError


class Altered:
    def __init__(self,p):
        self.p=p
        self.name=p.name
    def read_bytes(self):
        return self.p.read_bytes()+b" "


class BuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files,cls.d=B.assemble(a.merged,a.semantic,a.proof,a.catalog,a.rom,a.mask)
    def test_repeatable_exact_runtime_patch(self):
        for n,x in self.files.items():
            self.assertEqual((a.package/n).read_bytes(),x)
        self.assertEqual([k for k in self.files if k.endswith(".html")],["START_RU.html"])
        for n,s in B.REFS.items():
            self.assertEqual(B.sha(self.files[n]),s)
        with B.exact_zip(a.merged,B.MERGED_SHA) as z:
            old=z.read("serve.py").decode()
            new=self.files["serve.py"].decode()
            nonce_line=next(l for l in new.splitlines(keepends=True) if 'id="fullOnlineSemanticData"' in l)
            self.assertEqual(new.replace(nonce_line,"").replace(B.sha(self.files["START_RU.html"]),B.HTML_SHA),old)
            orig=z.read("START_RU.html").decode()
            scripts=re.compile(r"<script>([\s\S]*?)</script>")
            before=scripts.findall(orig)
            after=scripts.findall(self.files["START_RU.html"].decode())
            self.assertEqual(before[:4],after[:4])
            self.assertEqual(len(after),len(before)+1)

    def test_reject_wrong_exact_inputs_before_display(self):
        paths=[a.merged,a.semantic,a.proof,a.catalog,a.rom,a.mask]
        for index,rx in ((0,"wrong SHA"),(1,"wrong SHA"),(2,"wrong SHA"),(3,"structural catalog SHA"),
                         (4,"original ROM"),(5,"original mask")):
            with self.subTest(index=index), self.assertRaisesRegex(ValueError,rx):
                changed=paths.copy()
                changed[index]=Altered(paths[index])
                B.assemble(*changed)
        with self.assertRaisesRegex(EvidenceError,"ROM/profile"):
            B.assemble(a.merged,a.semantic,a.proof,a.catalog,a.b20,a.mask)

    def test_exact_transaction_receipt_before_witness_projection(self):
        class DriftedProof:
            def __init__(self,z):
                self.z=z
            def read(self,n):
                raw=self.z.read(n)
                return raw.replace(b";86;85;0",b";86;85;1") if n.endswith("B/vm_transactions.csv") else raw
        c=check_catalog(a.catalog.read_bytes())["variants"]["b25"]
        with B.exact_zip(a.proof,B.PROOF_SHA) as z:
            with self.assertRaisesRegex(ValueError,"receipt/member mismatch"):
                B.qualify(DriftedProof(z),self.d,c,a.rom.read_bytes())
        self.assertEqual(self.d["proof"]["mode"],"ARCHIVED_VIRTUAL_EVIDENCE_ONLY")
        self.assertEqual([p["cell_raw"] for p in self.d["proof"]["phases"].values()],[85,86,85])

    def test_unknown_and_exact_source_numbers(self):
        self.assertEqual(sum(m["meaning_status"]=="UNKNOWN" for m in self.d["maps"]),83)
        self.assertEqual(sum(len(m["uses"]) for m in self.d["maps"]),17)
        self.assertEqual(len(self.d["sources"]),24)
        self.assertTrue(all(not m["editable"] and m["physical_label"] is None for m in self.d["maps"]))
        w=next(m for m in self.d["maps"] if m["header_cpu"]=="F838")
        self.assertEqual(len(w["uses"]),1)
        self.assertIn("8×1",w["notes"][0])
        self.assertEqual(w["uses"][0]["descriptor_cpu"],"829E")
        self.assertEqual(w["uses"][0]["sink_pc"],"B880")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for key in ("merged","semantic","proof","catalog","rom","mask","b20","package"):
        p.add_argument("--"+key,type=Path,required=True)
    a=p.parse_args()
    unittest.main(argv=[__file__],verbosity=2)
