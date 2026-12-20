"""Offline verification and negative regression using the one captured run."""
import argparse,tempfile,unittest
from pathlib import Path
from shutil import copytree
import fresh_bridge as F
import rpm_profile as P

def change_cell(blob,line,col,value):
    data=F.lines(blob)
    row=data[line-1].split(";");row[col]=str(value)
    data[line-1]=";".join(row)
    return ("\n".join(data)+"\n").encode("ascii")

class Tests(unittest.TestCase):
    def test_only_fixed_new_profile_and_safe_existing_renderer(self):
        c=P.bench()
        self.assertTrue(P.matches(c));self.assertFalse(P.matches(P.bench(P.OLD)))
        for updates in ({"rpm_nominal":2499},{"rpm_nominal":2500.0},{"phase_enabled":False},
            {"phase_enabled":1},{"steps":[{"cycle":400000,"adc_channel":0,"raw10":400}]},
            {"adc_raw10":[400]*8},{"duration_model_cycles":12000000},{"address":4472}):
            with self.subTest(changes=updates):self.assertFalse(P.matches({**c,**updates}))
        with self.assertRaisesRegex(ValueError,"invalid ADC step"):
            F.render({**c,"steps":[{"cycle":800000,"rpm_nominal":2000}]})

    def test_unchanged_2000_reference_only(self):
        a=P.archive(P.REF,opcode)
        x=manifest["terminal"]
        self.assertEqual(a["role"],"ARCHIVED_2000_NOT_NEW_RUN")
        self.assertFalse(a["fresh_run"])
        self.assertEqual(a["native_steady_word4472_raw"],8000)
        self.assertEqual(a["input_hsi1"]["input_edge_count"],4837)
        self.assertNotEqual(a["input_tape_sha256"],manifest["input_tape_sha256"])
        self.assertNotEqual(a["terminal"]["steps"],x["steps"])

    def test_native_graph_source_without_adc_seq(self):
        r,points=P.prove(files,manifest["terminal"],opcode,P.NEW)
        self.assertEqual([r["all_speed_rows_T1_T2_checked"],r["steady_e05b_rows"]],[155,153])
        self.assertTrue(all(x["source_seq"] is None and "seq" not in x for x in points))
        self.assertTrue(all(p["source_member_sha256"]==F.sha(files[P.SPEED]) and p["plot_raw"]==10000 for p in points))
        self.assertEqual(points[0]["source_raw_csv"],"383392;e05b;10000;62;23963;160")
        self.assertEqual(r["sector_hypothesis"]["derived_T1_delta"],4000)

    def test_negative_t1_t2_word_and_pc(self):
        for col,value,error in ((4,23962,"RPM_NATIVE_T1"),(5,161,"RPM_NATIVE_T2"),
            (2,8000,"RPM_STEADY_WORD4472"),(1,"e052","RPM_NATIVE_TIME_OR_PC")):
            with self.subTest(col=col), self.assertRaisesRegex(ValueError,error):
                P.prove({**files,P.SPEED:change_cell(files[P.SPEED],4,col,value)},manifest["terminal"],opcode,P.NEW)

    def test_negative_tape_polarity_interval(self):
        tape=files["input_tape.csv"]
        for old,new in ((b"121600;HSI;1;1",b"121600;HSI;1;0"),
                        (b"121600;HSI;1;1",b"121602;HSI;1;1")):
            with self.subTest(change=new),self.assertRaisesRegex(ValueError,"RPM_FORMATTED_HSI_TIMING_OR_POLARITY"):
                P.schedule(tape.replace(old,new,1),P.NEW,P.HORIZON)

    def test_stale_or_other_receipt(self):
        with self.assertRaisesRegex(ValueError,"TRUSTED_EXPORT_SHA"):
            F.verify_bundle(capture,F.parse((P.REF/"launcher_receipt.json").read_bytes()))
        with self.assertRaisesRegex(ValueError,"SOURCE_MANIFEST_REPLAY"):
            F.verify_bundle(capture,{**receipt,"job_id":"job-"+"9"*32})

    def test_witness_reconstructs_original(self):
        r=P.verify(capture,receipt,rom)
        self.assertFalse(r["fresh_run"])
        self.assertEqual(F.canonical(r),(proof/"witness.json").read_bytes())
        self.assertEqual(r["status"],"VERIFIED_HOST_ARCHIVE_REOPENED")
        with self.assertRaisesRegex(ValueError,"PIN_MISMATCH"):P.static(wrong_rom)

    def test_reference_manifest_member_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            a=Path(tmp)/"ref";copytree(P.REF,a)
            p=a/P.SPEED;p.write_bytes(p.read_bytes().replace(b";8000;",b";9999;",1))
            with self.assertRaisesRegex(ValueError,"PIN_MISMATCH"):P.archive(a,opcode)

    def test_window_without_qualified_active_run(self):
        b=P.ProfileBridge.__new__(P.ProfileBridge);b.current=None
        ids={k:receipt[k] for k in F.TOKEN_KEYS}
        req={**ids,"start":320000,"end":550000,"series":P.SERIES,"limit":400}
        with self.assertRaisesRegex(ValueError,"NO_ACTIVE_RUN"):b.request("window",req)
        class Other:
            def check(self,given):
                if given!=ids:raise ValueError("STALE_OR_FOREIGN_RUN")
        b.current=Other()
        with self.assertRaisesRegex(ValueError,"RPM_WINDOW_NOT_QUALIFIED"):b.request("window",req)
        with self.assertRaisesRegex(ValueError,"STALE_OR_FOREIGN_RUN"):
            b.request("window",{**req,"run_id":"run-"+"0"*32})
        with self.assertRaisesRegex(ValueError,"QUERY_FIELDS"):b.request("window",{**req,"seq":4})

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("proof",type=Path);ap.add_argument("rom",type=Path);ap.add_argument("wrong_rom",type=Path)
    a=ap.parse_args();proof,rom,wrong_rom=a.proof,a.rom,a.wrong_rom
    capture=proof/"capture.zip";receipt=F.parse(F.block(proof/"launcher_receipt.json",16384))
    files,manifest=F.read_bundle(capture,receipt);opcode=P.static(rom)
    unittest.main(argv=["test_rpm_profile","-v"])
