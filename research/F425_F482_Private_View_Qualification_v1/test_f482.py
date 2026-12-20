#!/usr/bin/env python3
"""Negative tests use copied CSV/JSON in memory, no model operations."""
import argparse,csv,io,json,unittest
from pathlib import Path
import verify_f482 as f
MEM="B/native/native_access.csv"
def edit(f0,name,seq,**change):
    a=f.rd(f0[name]);b=[x for x in a if x["seq"]==str(seq)]
    assert len(b)==1;b[0].update({k:str(v) for k,v in change.items()})
    w=io.StringIO();d=csv.DictWriter(w,fieldnames=a[0],delimiter=";",lineterminator="\n")
    d.writeheader();d.writerows(a);return {**f0,name:w.getvalue().encode()}
class Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f=f.open_capture(a.capture);cls.base=f.open_base(a.m13)
        cls.r=f.seal(a.rom,32768,f.ROM);cls.m=f.seal(a.mask,8192,f.MASK)
    def bad(self,expected,n,seq,**patch):
        with self.assertRaisesRegex(ValueError,expected):
            f.content(edit(self.f,n,seq,**patch),self.r,self.m)
    def test_01_exact_pair_and_archived_scope(self):
        w=f.main(a)
        self.assertFalse(w["fresh_archive_reopen"]);self.assertEqual(w["new_model_runs_in_verifier"],0)
        self.assertEqual([w["lanes"][k]["q8_math"]["r48"] for k in ("A","B")],[17314,17501])
        self.assertEqual([w["lanes"][k]["AD"]["raw_new"] for k in ("A","B")],[61,60])
    def test_02_witness_claim_without_actual_treatment(self):
        self.bad("ONLY_QUALIFIED_F482_OPERAND",MEM,449,value_raw=66)
    def test_03_same_raw_neighbor_not_allowed(self):
        self.bad("EXACT_MATCHED_NATIVE_ADDRESS_AND_CURSOR",MEM,449,requested_addr="f483",cpu_addr="f483")
    def test_04_second_calibration_byte_not_allowed(self):
        self.bad("NO_EDIT_IN_OTHER_ROM_READ",MEM,487,value_raw=73)
    def test_05_delayed_fake_restore_rejected(self):
        self.bad("EXACT_APPLY_RESTORE_BEFORE_NEXT_OPERAND","B/native/view_events.csv",2,tick=5517703)
    def test_06_same_high_byte_not_proof_of_exact_Q(self):
        self.bad("INDEPENDENT_ARITHMETIC_AND_FULL_NATIVE_Q8",MEM,526,value_raw=94)
    def test_07_following_F337_is_not_F425(self):
        self.bad("NATIVE_IMMEDIATE_PLUS_THEN_TABLE_SUBTRACTION",MEM,772,value_raw=35)
    def test_08_AD_publication_is_real_not_inferred(self):
        self.bad("NO_GLOBAL_ROLLBACK_AND_FIRST_R20_OVERWRITE",MEM,814,value_raw=61)
    def test_09_E597_actually_consumes_treated_AD(self):
        self.bad("ACTUAL_AD_READ_IN_E597_WITHOUT_INTERVENING_WRITE","B/native/ad_chain.csv",2,value_raw=61)
    def test_10_no_branch_proof_from_changed_AD_alone(self):
        self.bad("EXACT_OBSERVED_E597_PATH","B/native/ad_compare_steps.csv",3,next_pc="e5ca")
    def test_11_no_view_left_on_at_later_reread(self):
        self.bad("NO_EDIT_IN_OTHER_ROM_READ",MEM,2210,value_raw=67)
    def test_12_self_resealed_receipt_not_trusted(self):
        rc=f.j(self.f["pair_receipt.json"]);rc["runs"][1]["terminal"]["steps"]="539078"
        with self.assertRaisesRegex(ValueError,"EXTERNAL_PAIR_RECEIPT_SHA"):
            f.bind({**self.f,"pair_receipt.json":json.dumps(rc).encode()},self.base,self.r,self.m)
    def test_13_old_control_bytes_cannot_become_treatment_lane(self):
        with self.assertRaisesRegex(ValueError,"DETACHED_NATIVE_MEMBER_HASH:B"):
            f.bind({**self.f,MEM:self.f["A/native/native_access.csv"]},self.base,self.r,self.m)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("capture","m13","rom","mask"):p.add_argument(n,type=Path)
    a=p.parse_args()
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Test))
    if not result.wasSuccessful():raise SystemExit(1)
