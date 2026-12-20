#!/usr/bin/env python3
"""Read-only forensic negatives; all modifications are to in-memory evidence copies."""
from pathlib import Path
import argparse,copy,csv,io,json,unittest
import verify_f838 as f
M="native/native_access.csv"
def edit(files,n,seq,**kv):
    z=f.rd(files[n]);u=[x for x in z if x["seq"]==str(seq)]
    assert len(u)==1;u[0].update({k:str(v) for k,v in kv.items()})
    o=io.StringIO()
    w=csv.DictWriter(o,fieldnames=z[0],delimiter=";",lineterminator="\n");w.writeheader();w.writerows(z)
    return {**files,n:o.getvalue().encode()}
class Unit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files=f.open_capture(args.capture);cls.r=f.sealed(args.rom,32768,f.ROM)
        cls.m=f.sealed(args.mask,8192,f.MASK);cls.old=f.record_old(args.old)
    def bad(self,error,n,seq,**change):
        with self.assertRaisesRegex(ValueError,error):
            f.prove(edit(self.files,n,seq,**change),self.r,self.m,self.old)
    def test_01_frozen_reopen_exact_q_census_and_scope(self):
        o=f.main(args)
        self.assertFalse(o["reopen_is_new_run"]);self.assertEqual(o["new_VM_runs_in_verifier"],0)
        self.assertEqual([x["q8_full"] for x in o["observed_829E_2d"]],[13458,17676])
        self.assertEqual(o["actual_82C2_F838_1d"],"NOT_OBSERVED_BOUNDED_PREFIX_ONLY")
    def test_02_equal_raw_in_neighbor_is_not_exact_cell(self):
        self.bad("EXACT_ACTIVE_CELL_READS_NOT_EQUAL_RAW_SUBSTITUTE",M,351,requested_addr="f85b",cpu_addr="f85b")
    def test_03_postincremented_R1A_not_descriptor_lookup(self):
        self.bad("NO_82C2_DATA_READ_OR_LOOKUP_IN_THIS_EXACT_BOUNDS","native/lookup_entries.csv",92,descriptor_r1a="82c2")
    def test_04_hiding_an_82C3_read_cannot_be_zero_bounded_lookup_result(self):
        self.bad("NO_82C2_DATA_READ_OR_LOOKUP_IN_THIS_EXACT_BOUNDS","native/descriptor_census.csv",1,
                  requested_addr="82c3",cpu_addr="82c3")
    def test_05_nonzero_column_weight_not_zero(self):
        self.bad("NATIVE_COLUMN_WEIGHT",M,1338,old_raw=0,value_raw=0)
    def test_06_equal_high_byte_does_not_prove_full_Q(self):
        self.bad("EXACT_FULL_NATIVE_Q",M,487,value_raw=145)
    def test_07_first_bypass_is_not_first_reader(self):
        self.bad("FIRST_READER_AND_FIRST_OVERWRITE_IN_ORDER","native/46d0_lifetime.csv",3,step=34497,tick=424972,pc="cfa2")
    def test_08_no_infer_nonzero_effect_from_46D0_value_alone(self):
        self.bad("REAL_46D0_CONSUMPTION_ZERO_PRODUCT",M,529,old_raw=1,value_raw=1)
    def test_09_irq_prefetch_may_not_be_retyped_as_lut_operand(self):
        self.bad("BYTE_ACCESS_REAL_OPCODE",M,387,phase="OP")
    def test_10_rehashed_receipt_not_a_trust_anchor(self):
        o=f.j(self.files["receipt.json"]);o["terminal"]["data_low_82C2"]="1"
        with self.assertRaisesRegex(ValueError,"EXTERNAL_DETACHED_RECEIPT"):
            f.bind({**self.files,"receipt.json":json.dumps(o).encode()},self.r,self.m)
    def test_11_archival_46D0_parity_not_forged(self):
        a=copy.deepcopy(self.old);a[8]["d2"]="56"
        with self.assertRaisesRegex(ValueError,"HISTORICAL_CONTEXT_NOT_RELABELED_NATIVE"):
            f.prove(self.files,self.r,self.m,a)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("capture","rom","mask","old"):p.add_argument(k,type=Path)
    args=p.parse_args()
    out=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Unit))
    if not out.wasSuccessful():raise SystemExit(1)
