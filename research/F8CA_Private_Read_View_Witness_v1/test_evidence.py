#!/usr/bin/env python3
"""Archive and refusal tests. These tests never execute the model."""
from pathlib import Path
import argparse, copy, json, shutil, tempfile, unittest
from launch import BASE, PINS, canon, inventory, sha, within
from verify import ORIGINAL_RECEIPT, verify, exact_images, read_run, reconstruct

class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rom=within(args.rom,32768,PINS["rom"],32768)
        cls.mask=within(args.mask,8192,PINS["mask"],8192)
        cls.report=verify(args.capture,cls.rom,cls.mask,ORIGINAL_RECEIPT,args.semantic)
    def test_actual_receive_effect_and_after_restore(self):
        r=self.report
        self.assertEqual((r["calls_reconstructed_per_A_and_B"],r["digital_filter_delta"]),(16,55808))
        self.assertEqual((r["A_target"]["q8_8"],r["B_target"]["q8_8"]),(9472,9728))
        self.assertEqual((r["next_same_axis_A"]["q8_8"],r["next_same_axis_B"]["q8_8"]),(9472,9472))
        self.assertNotEqual(r["next_same_axis_B"]["filter_out_raw_u32"],r["next_same_axis_A"]["filter_out_raw_u32"])
        self.assertEqual(r["next_use_hypothetical_retained_view_filter_raw"],10562100)
    def test_independent_row_mutations(self):
        self.assertEqual(len(self.report["semantic_mutations_rejected"]),7)
    def test_recomputed_self_digest_not_external_authority(self):
        with tempfile.TemporaryDirectory() as td:
            alt=Path(td)/"fake"
            shutil.copytree(args.capture,alt)
            p=alt/"A"/"f8c4_access.csv"
            b=p.read_bytes().replace(b"3;R;36f0;f8ca;37;37;0",b"3;R;36f0;f8cb;37;37;0",1)
            self.assertNotEqual(b,p.read_bytes())
            p.write_bytes(b)
            r=alt/"receipt.json"
            payload=json.loads(r.read_bytes())
            for case in payload["runs"]:
                if case["case"]=="A":case["members"][p.name]=inventory(b)
            r.write_bytes(canon(payload))
            self.assertNotEqual(sha(r.read_bytes()),ORIGINAL_RECEIPT)
            with self.assertRaisesRegex(ValueError,"PIN_OR_LENGTH:receipt.json"):
                verify(alt,self.rom,self.mask,ORIGINAL_RECEIPT,args.semantic)
    def test_native_blob_changed_receipt_kept(self):
        with tempfile.TemporaryDirectory() as td:
            alt=Path(td)/"fake"
            shutil.copytree(args.capture,alt)
            p=alt/"B"/"f8c4_access.csv"
            b=p.read_bytes()
            self.assertIn(b";f8ca;37;38;1",b)
            p.write_bytes(b.replace(b";f8ca;37;38;1",b";f8ca;37;39;1",1))
            with self.assertRaisesRegex(ValueError,"TRUSTED_NATIVE_MEMBER_MISMATCH"):
                verify(alt,self.rom,self.mask,ORIGINAL_RECEIPT,args.semantic)
    def test_stock_image_pin(self):
        stock=bytearray(self.rom);stock[0x78ca]=38
        with self.assertRaisesRegex(ValueError,"ORIGINAL_STOCK_PINS"):
            exact_images(bytes(stock),self.mask)
    def test_mixed_profile_and_passive_fixture_boundaries(self):
        self.assertFalse(self.report["catalog_editable"])
        self.assertFalse(self.report["whole_state_rollback"])
        self.assertFalse(self.report["native_permissions"])
        self.assertFalse(self.report["prior_read_only_candidate"]["f8cb_edit_applied"])
        self.assertEqual(self.report["passive_nonobserved_reference_equal_native_members"],12)
        self.assertEqual(self.report["terminal"]["overshoot"],7)

if __name__=="__main__":
    cli=argparse.ArgumentParser()
    for k in ("capture","rom","mask"):cli.add_argument("--"+k,required=True,type=Path)
    cli.add_argument("--semantic",type=Path)
    args=cli.parse_args()
    expect=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(EvidenceTests))
    if not expect.wasSuccessful():raise SystemExit(1)
