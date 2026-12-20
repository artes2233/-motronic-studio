"""Offline tests of the frozen RPM A/B/A capture; never starts a worker."""
import argparse, unittest
from pathlib import Path
import fresh_bridge as F
import rpm_aba_profile as A
import rpm_aba_plan as P
import rpm_profile as R

class Gates(unittest.TestCase):
    def test_new_prefix_and_previous_renderer_is_unchanged(self):
        d,t,h=P.rendered(P.config())
        self.assertEqual(F.render(P.config()),(d,t,h))
        self.assertEqual(P.audit(t)[0]["events"],4064)
        d2,t2,h2=F.render(R.bench())
        self.assertEqual(F.sha(d2),"f437981df1b3970805348f3f4f2e21e7528937d8935ea089b722653d3cb40828")
        self.assertEqual(F.parse(d2)["rpm_nominal"],2500)
        self.assertEqual(h2,10123459)

    def test_before_worker_exact_pins_no_dynamic_parameters(self):
        for changes in ({"phase_policy":"hardware_lock"},{"duration_model_cycles":8912346},
                        {"steps_model_rpm":[{"start_group":9,"model_rpm":1600}]},
                        {"steps_model_rpm":[{"start_group":8,"model_rpm":1600.0},{"start_group":16,"model_rpm":2000}]},
                        {"adc_raw10":[0]*8},{"addr":"4472"},{"first_group_tick":120002}):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError,"RPM_ABA_EXACT_PREPLANNED"):
                F.render({**P.config(),**changes})

    def test_exact_edge_boundaries_and_p23_indices(self):
        w,e=P.audit(files["input_tape.csv"])
        self.assertEqual((w["hsi1_edges"],w["p23_events"]),(4020,35))
        self.assertEqual([a["gap_model_ticks"] for a in w["transition_boundaries"]],[10500,12000])
        self.assertEqual([(a["last_prior_edge"]["tape_line"],a["first_new_edge"]["tape_line"])
                         for a in w["transition_boundaries"]],[(946,947),(1882,1883)])
        self.assertEqual([(x["tape_line"],x["ordinal"]) for x in e[-1:]],[(4064,4020)])
        self.assertEqual({r["twice_nominal_slot"] for r in w["p23_tape_rows"]},{6,11})

    def test_tape_reject_wrong_boundary_phase_polarity_and_foreign_kind(self):
        old=files["input_tape.csv"]
        variants=((b"2042500;HSI;1;1",b"2042498;HSI;1;1"),(b"4442000;HSI;1;1",b"4442000;HSI;1;0"),
                  (b"2347500;P23;0;0",b"2347498;P23;0;0"),(b"2042500;HSI;1;1",b"2042500;RAM;1;1"))
        for sample,bad in variants:
            self.assertIn(sample,old)
            mutated=old.replace(sample,bad,1)
            self.assertNotEqual(mutated,old)
            with self.subTest(bad=bad),self.assertRaisesRegex(ValueError,"RPM_ABA_"):P.audit(mutated)

    def test_capture_reopens_and_mixed_is_not_steady(self):
        w=A.verify(proof/"capture.zip",receipt,rom)
        self.assertEqual(F.canonical(w),(proof/"witness.json").read_bytes())
        self.assertFalse(w["fresh_run"])
        self.assertEqual([r["native_raw_values"] for r in w["plateaus"]],[[8000],[6400],[8000]])
        self.assertEqual([(p["raw"],p["interval"]["derived_t1_delta"],p["source_line"])
                          for p in w["transition_native_rows_not_plateau"]],[(7804,5125,24),(6530,6125,48)])

    def test_speed_member_wrong_observed_t1_t2_native_word_or_pc(self):
        for j,value,error in ((4,"0","OBSERVED_T1"),(5,"1","OBSERVED_T2"),
           (2,"10000","STEADY_E05B"),(1,"e052","SPEED_SOURCE_TIME")):
            rows=F.lines(files[R.SPEED]); a=rows[4].split(";");self.assertEqual(a[1],"e05b")
            a[j]=value;rows[4]=";".join(a)
            changed=("\n".join(rows)+"\n").encode()
            with self.subTest(field=j),self.assertRaisesRegex(ValueError,error):
                A.prove({**files,R.SPEED:changed},m["terminal"],R.static(rom))

    def test_witness_cannot_move_to_wrong_job_rom_or_export(self):
        with self.assertRaisesRegex(ValueError,"MISMATCH"):
            F.verify_bundle(proof/"capture.zip",{**receipt,"export_sha256":"0"*64})
        with self.assertRaisesRegex(ValueError,"SOURCE_MANIFEST_REPLAY"):
            F.verify_bundle(proof/"capture.zip",{**receipt,"job_id":"job-"+"0"*32})
        with self.assertRaisesRegex(ValueError,"PIN_MISMATCH"):R.static(wrong_rom)

    def test_dynamic_window_reject_unqualified_other_and_adc_seq_alias(self):
        b=A.ProfileBridge.__new__(A.ProfileBridge);b.current=None
        ids={k:receipt[k] for k in F.TOKEN_KEYS}
        req={**ids,"start":0,"end":5000000,"series":A.SERIES,"limit":400}
        with self.assertRaisesRegex(ValueError,"NO_ACTIVE_RUN"):b.request("window",req)
        class Other:
            def check(self,i):
                if i!=ids:raise ValueError("STALE_OR_FOREIGN_RUN")
        b.current=Other()
        with self.assertRaisesRegex(ValueError,"RPM_ABA_WINDOW_NOT_QUALIFIED"):b.request("window",req)
        with self.assertRaisesRegex(ValueError,"STALE_OR_FOREIGN_RUN"):b.request("window",{**req,"run_id":"run-"+"0"*32})
        with self.assertRaisesRegex(ValueError,"QUERY_FIELDS"):b.request("window",{**req,"seq":24})

if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("proof",type=Path);a.add_argument("rom",type=Path);a.add_argument("wrong_rom",type=Path)
    v=a.parse_args();proof,rom,wrong_rom=v.proof,v.rom,v.wrong_rom
    receipt=F.parse(F.block(proof/"launcher_receipt.json",16384))
    files,m=F.read_bundle(proof/"capture.zip",receipt)
    unittest.main(argv=["test_aba_profile","-v"])
