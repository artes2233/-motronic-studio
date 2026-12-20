"""Archive-only acceptance: no replay execution."""
import json,shutil,tempfile,unittest
from pathlib import Path
from launch import PINS,read,canon,record
from verify import parser,run,receipt_files,exact_sources,RECEIPT,CFAF
class TestProof(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.observed=run(args)
    def test_exact_nativeness_and_sinks(self):
        w=self.observed["native"];s=w["arithmetic_chain"]
        self.assertFalse(self.observed["permitted_write"])
        self.assertFalse(self.observed["this_reopen_is_fresh_run"])
        self.assertEqual((s["product"],s["normalized"],s["actual_44D4_word_raw"],s["actual_464A_raw"]),
                         (1328714818,2657429636,40549,241))
        self.assertEqual(s["new_pair_after_BD3A_raw"],1144678)
    def test_actual_zero_row_other_read_decoy_and_archived_profiles(self):
        w=self.observed["native"];q=w["q8_witness"]
        self.assertEqual((q["stock"],q["wrong_axis_D3_counterfactual"],q["inner_rows_q8"]),(32933,32768,[32933,33115]))
        self.assertEqual([(r["cpu_addr_hex"],r["effective_weight"]) for r in w["selected_raw_cells"]],
                         [("F13A","9/14"),("F13B","5/14"),("F146","0"),("F147","0")])
        self.assertEqual(len(w["bounded_stack_vector_entry_exception"]["observed_rows"]),8)
        b,c=self.observed["archived_B25_CFAF_not_claimed_new"]
        self.assertEqual(b["calls_row"],c["calls_row"])
        self.assertNotEqual(b["rom_sha256"],c["rom_sha256"])
        self.assertNotEqual(b["chain_member_sha256"],c["chain_member_sha256"])
    def test_seven_row_mutations_rejected(self):
        self.assertEqual(len(self.observed["negative_cases"]),7)
    def test_altered_buffer_cannot_override_detached_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            dst=Path(d)/"fake";shutil.copytree(args.capture,dst)
            acc=dst/"native"/"native_access.csv";src=acc.read_bytes()
            wrong=src.replace(b"3703;f13a;f13a;129;129",b"3703;f146;f146;129;129",1)
            self.assertNotEqual(src,wrong)
            acc.write_bytes(wrong)
            with self.assertRaisesRegex(ValueError,"DETACHED_NATIVE_MEMBER_PIN"):
                receipt_files(dst,RECEIPT)
            p=dst/"receipt.json";o=json.loads(p.read_bytes())
            o["member_inventory"]["native_access.csv"]=record(wrong)
            p.write_bytes(canon(o))
            with self.assertRaisesRegex(ValueError,"pin/size receipt.json"):
                receipt_files(dst,RECEIPT)
    def test_distinct_cfaf_is_not_b25_even_when_selected_table_matches(self):
        c=read(args.cfaf,32768,CFAF)
        m=read(args.mask,8192,PINS["mask"])
        with self.assertRaisesRegex(ValueError,"FULL_PROFILE_SHA_SEPARATION"):
            exact_sources(c,m,c,args.dot49,args.load)
if __name__=="__main__":
    args=parser().parse_args()
    res=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(TestProof))
    if not res.wasSuccessful():raise SystemExit(1)
