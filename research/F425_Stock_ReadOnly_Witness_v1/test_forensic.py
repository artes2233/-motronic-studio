#!/usr/bin/env python3
"""Exercise archived M13 evidence and deliberate negative inputs without native execution."""
import argparse,copy,csv,io,json,unittest
from pathlib import Path
import verify_f425 as f

def changed(c,n,key,value,replace):
    rows=f.rd(c[n])
    hits=[r for r in rows if r[key]==value]
    assert len(hits)==1
    hits[0].update(replace)
    out=io.StringIO()
    w=csv.DictWriter(out,fieldnames=rows[0],delimiter=";",lineterminator="\n")
    w.writeheader();w.writerows(rows)
    return {**c,n:out.getvalue().encode("ascii")}
A="native/native_access.csv"
class Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c,cls.o=f.native_bundle(args.capture)
        cls.m=f.sealed(args.mask,8192,f.MASK)
        cls.r=f.sealed(args.rom,32768,f.ROM)
        cls.old=f.old_member(args.historical)
    def check(self,b):
        return f.semantics(b,self.r,self.m,self.old)
    def test_01_actual_recovery_receipt_terminal_and_per_cell_chain(self):
        outcome=f.main(args)
        self.assertEqual(outcome["status"],"PASS");self.assertFalse(outcome["archive_reopen_fresh_run"])
        self.assertEqual(outcome["new_vm_runs_in_verifier"],0)
        self.assertEqual([x["observed_cell_read_count"] for x in outcome["cases"]],[2,6])
        self.assertEqual([x["row_math"]["q8_full"] for x in outcome["cases"]],[17314,17314])
        self.assertEqual([x["first_overwrite_r20"]["word_new"] for x in outcome["cases"]],[3480,4522])
    def test_02_equal_raw_neighbor_with_same_retained_values_not_same_cell(self):
        forged=changed(self.c,A,"seq","2205",{"requested_addr":"f482","cpu_addr":"f482"})
        with self.assertRaisesRegex(ValueError,"EXACT_BODY_READ_PC_ADDRESS_RAW"):self.check(forged)
    def test_03_actual_D2_source_not_substitutable_by_identity_name(self):
        forged=changed(self.c,A,"seq","1700",{"requested_addr":"d3","cpu_addr":"d3"})
        with self.assertRaisesRegex(ValueError,"EXACT_OPERAND_AT_NATIVE_OPCODE:36a9:0xd2"):self.check(forged)
    def test_04_column_slope_zero_is_not_column_weight_zero(self):
        forged=changed(self.c,A,"seq","2214",{"value_raw":"0","old_raw":"0"})
        with self.assertRaisesRegex(ValueError,"NATIVE_NONZERO_COLUMN_WEIGHT_ZERO_SLOPE"):self.check(forged)
    def test_05_equal_return_high_byte_cannot_rewrite_full_q8(self):
        forged=changed(self.c,A,"seq","2334",{"value_raw":"160"})
        with self.assertRaisesRegex(ValueError,"NATIVE_FULL_Q8_OUTPUT_AND_ROW_WEIGHT"):self.check(forged)
    def test_06_same_value_write_cannot_hide_an_earlier_AD_value(self):
        forged=changed(self.c,A,"seq","814",{"old_raw":"61"})
        with self.assertRaisesRegex(ValueError,"ACTUAL_AD_SINK_AND_FIRST_REAL_R20_OVERWRITE"):self.check(forged)
    def test_07_actual_first_R20_overwrite_not_inferred_without_write(self):
        forged=changed(self.c,A,"seq","3322",{"kind":"R","old_raw":"17"})
        with self.assertRaisesRegex(ValueError,"NO_HIDDEN_R20_OVERWRITE_BEFORE_SINK"):self.check(forged)
    def test_08_irq_entry_not_a_retired_lookup_operand(self):
        forged=changed(self.c,A,"seq","1230",{"phase":"ENTRY"})
        with self.assertRaisesRegex(ValueError,"IRQ_PREFETCH_EXACT_LAYOUT"):self.check(forged)
    def test_09_old_archive_context_not_relabelled(self):
        old=copy.deepcopy(self.old);old[3906]["d2"]="30"
        with self.assertRaisesRegex(ValueError,"ARCHIVED_PROJECTION_NOT_NATIVE_REPLAY_TRANSPLANT"):
            f.semantics(self.c,self.r,self.m,old)
    def test_10_external_detached_pin_rejects_forged_receipt(self):
        o=copy.deepcopy(self.o);o["terminal"]["terminal_tick"]="7200018"
        c={**self.c,"receipt.json":json.dumps(o,sort_keys=True).encode("ascii")}
        with self.assertRaisesRegex(ValueError,"EXTERNAL_DETACHED_RECEIPT_SHA"):f.trust(c,o,self.m,self.r)
    def test_11_tape_role_cannot_be_replayed_as_a_different_input(self):
        forged=changed(self.c,"native/applied_inputs.csv","seq","1",{"kind":"P23","raw":"0"})
        with self.assertRaisesRegex(ValueError,"EXACT_SENSOR_INPUT_ROLE_AND_VALUE"):f.applied(forged)
    def test_12_same_cell_rom_sha_is_not_whole_profile(self):
        b=bytearray(self.r);b[0x02]^=1
        with self.assertRaisesRegex(ValueError,"EXACT_B25_ORIGINALS"):f.trust(self.c,self.o,self.m,bytes(b))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("capture","rom","mask","historical"):p.add_argument(k,type=Path)
    args=p.parse_args();args.capture_sha=f.ZIP;args.receipt_sha=f.REC
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Test))
    if not result.wasSuccessful():raise SystemExit(1)
