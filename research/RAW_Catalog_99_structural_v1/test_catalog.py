import json
import unittest
import hashlib
from pathlib import Path
from copy import deepcopy
from catalog_builder import HERE, KEYS, ROM, build, check, dump
from read_only import select_bytes, select, EXAMPLE_SHA256

class ReadOnlyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=(HERE/"catalog.json").read_bytes()
        cls.cat=json.loads(cls.data)
        cls.expected=build(projection=cls.cat)

    def test_projection_rebuilt(self):
        check({k:(HERE/k).read_bytes() for k in self.expected}, self.expected)

    def test_profiles(self):
        for k in KEYS:
            v=select_bytes(self.data,ROM[k])
            self.assertEqual(v["rom_sha256"],ROM[k])
            self.assertEqual(len(v["maps"]),99)
            self.assertTrue(all(m["editable"] is False and m["unit"] is None and
                                m["label"] is None for m in v["maps"]))
            with self.assertRaises(TypeError):
                v["maps"][0]["cells_raw"][0]=1

    def test_unmatched_rom(self):
        with self.assertRaises(ValueError): select_bytes(self.data,"0"*64)
        with self.assertRaises(ValueError): select(bytes(32768))
        with self.assertRaises(ValueError): select(bytes(32767))

    def test_raw_and_axis_mutation(self):
        for kind in ("cell","delta"):
            content=deepcopy(self.cat)
            m=content["variants"]["b25"]["maps"][0]
            arr=m["cells_raw"] if kind=="cell" else m["axes"][0]["deltas_raw"]
            arr[0]^=1
            with self.assertRaises(ValueError): select_bytes(dump(content),ROM["b25"])
            with self.assertRaises(ValueError): build(projection=content)

    def test_metadata_changes_denied(self):
        for key,value in [("editable",True),("unit","ms"),("index",0),("shape",[6,6]),
                          ("offset",0),("header_cpu","EEEE"),("label","invented")]:
            content=deepcopy(self.cat)
            content["variants"]["b25"]["maps"][0][key]=value
            with self.assertRaises(ValueError): select_bytes(dump(content),ROM["b25"])
        with self.assertRaises(ValueError): select_bytes(self.data[:-1],ROM["b25"])

    def test_missing_slot_and_variant_swap_denied(self):
        for k in ("slot","variant"):
            content=deepcopy(self.cat)
            variants=content["variants"]
            if k=="slot": variants["b25"]["maps"].pop()
            else: variants["b25"],variants["b20"]=variants["b20"],variants["b25"]
            with self.assertRaises(ValueError): build(projection=content)

    def test_readonly_example(self):
        b=(HERE/"b25_readonly_example.json").read_bytes()
        example=json.loads(b)
        self.assertEqual(hashlib.sha256(b).hexdigest(),EXAMPLE_SHA256)
        self.assertIs(example["read_only"],True)
        self.assertEqual(example["rom_sha256"],ROM["b25"])
        self.assertEqual(len(example["maps"]),1)
        source=self.cat["variants"]["b25"]["maps"][32]
        self.assertEqual(source["header_cpu"],"F20A")
        self.assertEqual(source["offset"],example["maps"][0]["offset"])
        self.assertEqual(source["shape"],[6,7])
        bad=dict(self.expected)
        example["read_only"]=False
        bad["b25_readonly_example.json"]=dump(example)
        with self.assertRaises(ValueError): check(bad,self.expected)

    def test_alias_and_axis_only_change(self):
        m=self.cat["variants"]["b25"]["maps"][92]
        self.assertEqual((m["header_cpu"],m["body_cpu"],m["shape"]),("F838","F84C",[8,8]))
        self.assertEqual([v["shape"] for v in m["views"]], [[8,8],[8,1]])
        self.assertIsNone(m["views"][1]["body_cpu"])
        diff=json.loads(self.expected["comparison.json"])["b25_vs_b20"]
        axis_only=[r["header_cpu"] for r in diff["changes"] if not r["body_changed"]]
        self.assertEqual(axis_only,["EF60"])

if __name__=="__main__":
    unittest.main(verbosity=2)

