"""Reopen, test exact A/B authorities and tampered copies. No VM execution."""
from pathlib import Path
import json,shutil,tempfile,unittest
from launch import canon,entry
from verify import DETACHED,capture_files,parser,result
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r=result(args)
    def test_observed_exact_two_reads_and_first_downstream(self):
        r=self.r["evidence"]
        self.assertEqual([(e["pc"],e["source_access_seq"],e["stock_raw"],e["effective_raw"]) for e in
                          r["effective_reads"]],[("3703","543","129","130"),("3710","570","129","130")])
        self.assertEqual(r["same_M10_native_member_count_for_A"],5)
        self.assertEqual((r["target_q8_delta"],r["target_product_delta"],r["target_44D4_delta"]),
                         (165,6657090,203))
        self.assertEqual(r["apply_restore"][1]["tick"],"18313792")
    def test_after_removal_different_axis_and_real_sink_overwrite(self):
        r=self.r["evidence"]
        self.assertFalse(r["later_same_cell_reread_observed"])
        self.assertFalse(r["whole_state_rollback"])
        self.assertFalse(r["catalog_editable"])
        self.assertFalse(self.r["permission_to_write"])
        self.assertEqual(len(r["changed_prev_value_only"]),2)
        a,b=r["later_stock_A"],r["later_stock_B"]
        self.assertEqual((a["axis_d2"],b["axis_d2"],a["before_native_9B9A_store_raw_u16"],
                   b["before_native_9B9A_store_raw_u16"],a["native_9B9A_store_raw_u16"],
                   b["native_9B9A_store_raw_u16"]),(12,12,40549,40752,37867,37867))
    def test_eight_semantic_mutants_rejected(self):
        self.assertEqual(len(self.r["mutations_rejected"]),8)
    def test_attacker_cannot_resign_self_reported_capture(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"capture";shutil.copytree(args.capture,p)
            n=p/"B"/"view_reads.csv";old=n.read_bytes()
            b=old.replace(b";f13a;f13a;129;130",b";f146;f146;129;130",1)
            self.assertNotEqual(old,b);n.write_bytes(b)
            with self.assertRaisesRegex(ValueError,"TRUSTED_MEMBER_PIN"):
                capture_files(p,DETACHED)
            rec=p/"receipt.json";j=json.loads(rec.read_bytes())
            j["runs"][1]["members"]["view_reads.csv"]=entry(b)
            rec.write_bytes(canon(j))
            with self.assertRaisesRegex(ValueError,"PIN_OR_SIZE:receipt.json"):
                capture_files(p,DETACHED)
if __name__=="__main__":
    args=parser().parse_args()
    q=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not q.wasSuccessful():raise SystemExit(1)
