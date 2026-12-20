"""Positive and negative tests on the exact delivered delta and accepted sources."""
import argparse
import json
import unittest
from copy import deepcopy
from pathlib import Path

import build_semantic_delta as B
import semantic_loader as V


class LoaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.delta=(OUT/"semantic_delta.json").read_bytes()
        cls.witness=(OUT/"witnesses.json").read_bytes()
        cls.report=json.loads((OUT/"report.json").read_bytes())
        cls.cat=(ROOT/B.CATALOG_FILE).read_bytes()
        cls.rom={p:(ROOT/n).read_bytes() for p,n in B.ROM_FILES.items()}
        cls.mask=(ROOT/B.MASK_FILE).read_bytes()
        cls.d0=json.loads(cls.delta)
        cls.w0=json.loads(cls.witness)
        cls.archives={k:(ROOT/n).read_bytes() for k,(n,_,_) in B.SOURCE.items()}
    def view(self,p="b25",**kw):
        args=dict(catalog_json=self.cat,delta_json=self.delta,witnesses_json=self.witness,
                  rom=self.rom[p],mask=self.mask,trusted_delta_sha256=self.report["semantic_delta_sha256"],
                  expected_profile=p)
        args.update(kw)
        return V.load(**args)
    def reject_delta(self,d,rx,w=None):
        # Intentionally re-pin crafted malformed input only to reach the deeper validator.
        raw=V.encode(d)
        kwargs={"delta_json":raw,"trusted_delta_sha256":V.sha(raw)}
        if w is not None:
            kwargs["witnesses_json"]=w
        with self.assertRaisesRegex(V.EvidenceError,rx):
            self.view(**kwargs)
    @staticmethod
    def row(d,h,p="b25"):
        return next(m for m in d["variants"][p]["maps"] if m["header_cpu"]==h)
    def test_all_profiles_and_unknown(self):
        for p,rom in self.rom.items():
            with self.subTest(profile=p):
                z=self.view(p)
                self.assertFalse(z["editable"])
                self.assertEqual(z["rom_sha256"],V.sha(rom))
                self.assertEqual(z["mask_sha256"],V.MASK_SHA)
                self.assertEqual(len(z["maps"]),99)
                self.assertEqual(sum(bool(m["uses"]) for m in z["maps"]),16)
                self.assertEqual(sum(m["meaning_status"]=="UNKNOWN" for m in z["maps"]),83)
                self.assertEqual(sum(len(m["uses"]) for m in z["maps"]),17)
                self.assertTrue(all(m["physical_label"] is None and m["units"]["physical"]=="UNKNOWN" and
                                    m["editable"] is False for m in z["maps"]))
    def test_known_ports_scope_and_ambiguity(self):
        ee=self.row(self.d0,"EEFC")
        self.assertEqual({u["caller_pc"] for u in ee["uses"]},{"8C7D","8C88"})
        self.assertEqual({u["descriptor_cpu"] for u in ee["uses"]},{"81E4"})
        f=self.row(self.d0,"F838")
        self.assertEqual(len(f["uses"]),1)
        self.assertIn("вид 8×1",f["notes"][0])
        self.assertEqual(f["uses"][0]["sink_pc"],"B880")
        self.assertEqual(self.row(self.d0,"EF60")["uses"][0]["evidence_level"],"STOCK_STATIC_ONLY")
        self.assertEqual(self.row(self.d0,"F3AB")["uses"][0]["evidence_level"],"STATIC_AND_ISOLATED_SUMMARY")
        self.assertIn("D4 берётся из геометрии",self.row(self.d0,"F351")["uses"][0]["condition"])
    def test_wrong_rom_mask_profile(self):
        r=self.rom["b25"]
        for kw in ({"rom":r[:-1]+bytes([r[-1]^1])},{"rom":self.rom["b20"]},
                   {"expected_profile":"cfaf"},{"mask":self.mask[:-1]+bytes([self.mask[-1]^1])},
                   {"rom":b""}):
            with self.subTest(kw=set(kw)), self.assertRaisesRegex(V.EvidenceError,"ROM|mask"):
                self.view(**kw)
    def test_outer_hashes_distinct(self):
        for kw,rx in (({"delta_json":self.delta+b" "},"delta SHA"),
                      ({"catalog_json":self.cat+b" "},"catalog SHA"),
                      ({"witnesses_json":self.witness+b" "},"witness bundle SHA"),
                      ({"trusted_delta_sha256":""},"delta SHA")):
            with self.subTest(kw=set(kw)), self.assertRaisesRegex(V.EvidenceError,rx):
                self.view(**kw)
    def test_duplicate_json_keys(self):
        raw=self.delta.replace(b'"editable":false',b'"editable":true,"editable":false',1)
        with self.assertRaisesRegex(V.EvidenceError,"duplicate JSON key"):
            self.view(delta_json=raw,trusted_delta_sha256=V.sha(raw))
    def test_duplicate_semantic_site(self):
        d=deepcopy(self.d0)
        e=self.row(d,"F20A")
        dupe=deepcopy(e["uses"][0])
        dupe["condition"]="Альтернативное неоднозначное определение"
        e["uses"].append(dupe)
        self.reject_delta(d,"duplicate or ambiguous use-site")
    def test_geometry_not_overwritten(self):
        for field,val in (("body_cpu","F20A"),("slot_cpu","F8CE"),("header_cpu","F209"),
                          ("map_id",V.ROM_PINS["b20"]+":33")):
            d=deepcopy(self.d0)
            self.row(d,"F20A")[field]=val
            self.reject_delta(d,"geometry identity")
    def test_wrong_descriptor_and_stale_disassembly(self):
        d=deepcopy(self.d0)
        self.row(d,"F20A")["uses"][0]["descriptor_word"]="0000"
        self.reject_delta(d,"descriptor/slot")
        d=deepcopy(self.d0)
        op=self.row(d,"F20A")["uses"][0]["opcodes"][0]
        op["bytes_hex"]="ff"+op["bytes_hex"][2:]
        self.reject_delta(d,"stale opcode")
    def test_cross_rom_and_wrong_row_binding(self):
        for p,h in (("b20","F20A"),("b25","F838")):
            d=deepcopy(self.d0)
            self.row(d,"F20A")["uses"][0]["witnesses"][0]=self.row(d,h,p)["uses"][0]["witnesses"][0]
            self.reject_delta(d,"foreign or mismatched witness")
    def test_stale_row_excerpt_beneath_outer_hash(self):
        d=deepcopy(self.d0)
        w=deepcopy(self.w0)
        row=next(iter(w["rows"].values()))
        row["raw_line"]=row["raw_line"][:-1]+"9"
        raw=V.encode(w)
        d["witnesses_sha256"]=V.sha(raw)
        self.reject_delta(d,"stale or mismatched evidence row",raw)
        row["line_sha256"]=V.sha(row["raw_line"].encode())
        with self.assertRaisesRegex(V.EvidenceError,"stale original row"):
            V.verify_originals(V.encode(w),self.archives)
    def test_original_archives_and_archive_pin(self):
        stats=V.verify_originals(self.witness,self.archives)
        self.assertEqual(stats,{"source_archives":8,"members":45,"exact_excerpt_lines":72})
        archives=dict(self.archives)
        archives["v28"]+=b" "
        with self.assertRaisesRegex(V.EvidenceError,"stale original archive"):
            V.verify_originals(self.witness,archives)
    def test_no_writable_or_physical_override(self):
        for change in ({"editable":True},{"physical_label":"градусы"},
                       {"units":{"storage":"UINT8_RAW","physical":"rpm","physical_formula":"40*r"}}):
            d=deepcopy(self.d0)
            self.row(d,"F20A").update(change)
            self.reject_delta(d,"unsupported label, units, or edit")
        d=deepcopy(self.d0)
        unknown=next(m for m in d["variants"]["b25"]["maps"] if not m["uses"])
        unknown["raw_label_ru"]="Непроверенная гипотеза"
        self.reject_delta(d,"unknown map has a label")
        d=deepcopy(self.d0)
        self.row(d,"F0FC")["uses"][0]["formula"]="physical transfer curve"
        self.reject_delta(d,"unrecognized RAW operation")
    def test_formula_witness_without_a_geometry_sweep(self):
        c=V.check_catalog(self.cat)
        f=next(m for m in c["variants"]["b25"]["maps"] if m["header_cpu"]=="F20A")
        u=self.row(self.d0,"F20A")["uses"][0]
        ev=self.w0["rows"][u["witnesses"][0]]
        x=V.row_fields(self.w0["files"][ev["file_id"]],ev["raw_line"])
        q=V.q8_8(f,[int(x["cd"]),int(x["cb"])])
        self.assertEqual(q,int(x["vm_q8"]))
        self.assertEqual(q//256,int(x["ram4663"]))
        self.assertEqual(u["lookup_algorithm"],V.LOOKUP_SPEC["id"])
    def test_rebuild_byte_identical(self):
        delta,witness,report=B.build(ROOT)
        self.assertEqual(self.delta,delta)
        self.assertEqual(self.witness,witness)
        self.assertEqual((OUT/"report.json").read_bytes(),report)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--artifact-dir",type=Path,default=Path(__file__).resolve().parent)
    a=p.parse_args()
    ROOT,OUT=a.root,a.artifact_dir
    unittest.main(argv=[__file__],verbosity=2)
