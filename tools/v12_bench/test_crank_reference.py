import json
import math
import subprocess
import sys
import unittest
from pathlib import Path

from crank_reference import Motion, snapshot
from dual_bank import Bench, Controls, Mode, fixture_reply


def channels(motion, start=0., phases=(0.,60.), **kw):
    return snapshot("M70B50","test",1,motion,start,phases=phases,**kw)["channels"]


def trace(motion, start=0., phases=(0.,60.)):
    return [ch["model_tooth_passages"] for ch in channels(motion,start,phases)]


def partition(motion, parts, phases=(0.,60.)):
    angle=motion.old_deg
    v=motion.old_dps
    t=0.
    output=[[],[]]
    for dt in parts:
        m=Motion(angle,v,motion.accel_dps2,dt)
        for i, bank in enumerate(trace(m,t,phases)):
            output[i].extend(bank)
        angle,v=m.end_deg,m.end_dps
        t+=dt
    return output,angle,v


class CrankReferenceTests(unittest.TestCase):
    def test_constant_200rpm_two_revolutions(self):
        result=trace(Motion(0.,1200.,0.,.6))
        for events in result:
            self.assertEqual(len(events),116)
            self.assertEqual({e["slot"] for e in events},set(range(58)))
            self.assertEqual(sum(e["after_two_missing_slots"] for e in events),2)
            self.assertEqual(sum(e["slot"]==0 for e in events),2)
            self.assertEqual(sum(e["slot"]==57 for e in events),2)
            intervals=[(b["time_s"]-a["time_s"]) for a,b in zip(events,events[1:])]
            self.assertTrue(all(math.isclose(d,.005) or math.isclose(d,.015) for d in intervals))
            # Independent analytic expected passage times, no decoder.
            for e in events:
                self.assertAlmostEqual(e["angle_deg"]/1200,e["time_s"],places=12)
        common_a={e["angle_deg"]:e["time_s"] for e in result[0]}
        common_b={e["angle_deg"]:e["time_s"] for e in result[1]}
        self.assertGreater(len(common_a.keys() & common_b.keys()),100)
        self.assertTrue(all(common_a[q]==common_b[q] for q in common_a.keys() & common_b.keys()))
        # The two gap-following passages are 60 degrees/50ms apart
        # for the explicitly declared model geometry, not actual TDC.
        for a,b in zip([e for e in result[0] if e["slot"]==0],
                       [e for e in result[1] if e["slot"]==0]):
            self.assertAlmostEqual((b["angle_deg"]-a["angle_deg"])%360.,60.)
            self.assertAlmostEqual((b["time_s"]-a["time_s"])%.3,.05)

    def test_analytic_ramp_and_chunk_invariance(self):
        m=Motion(0.,0.,18000.,.2)
        one=trace(m)
        many,angle,v=partition(m,[.05]*4)
        self.assertAlmostEqual(angle,360.)
        self.assertAlmostEqual(v,3600.)
        for a,b in zip(one,many):
            self.assertEqual(len(a),58)
            self.assertEqual(len(a),len(b))
            for e,f in zip(a,b):
                self.assertEqual((e["angle_deg"],e["slot"]),(f["angle_deg"],f["slot"]))
                self.assertAlmostEqual(e["time_s"],f["time_s"],places=11)
                self.assertAlmostEqual(e["time_s"],math.sqrt(e["angle_deg"]/9000),places=12)

    def test_brake_stops_inside_step_no_phantom_teeth(self):
        m=Motion(0.,1200.,-12000.,.2)
        self.assertAlmostEqual(m.active_dt,.1)
        self.assertAlmostEqual(m.end_deg,60.)
        self.assertEqual(m.end_dps,0.)
        one=trace(m,phases=(0.,60.))
        many,angle,v=partition(m,[.025]*8)
        self.assertAlmostEqual(angle,60.)
        self.assertEqual(v,0.)
        self.assertEqual([len(x) for x in one],[10,8])
        for a,b in zip(one,many):
            self.assertEqual([e["angle_deg"] for e in a],[e["angle_deg"] for e in b])
            for x,y in zip(a,b):
                self.assertAlmostEqual(x["time_s"],y["time_s"],places=10)
                self.assertLessEqual(x["time_s"],.1+1e-10)
        self.assertEqual(trace(Motion(60.,0.,-12000.,.2)),[[],[]])

    def test_fractional_offset_and_no_double_endpoint(self):
        m=Motion(1.25,1200.,0.,.3)
        phases=(1.25,61.75)
        a=trace(m,phases=phases)
        b,_,_=partition(m,[.001,.049,.1,.15],phases)
        for x,y in zip(a,b):
            self.assertEqual(len(x),58)
            self.assertEqual([e["angle_deg"] for e in x],[e["angle_deg"] for e in y])
            self.assertEqual(len({e["angle_deg"] for e in y}),58)
            for e,f in zip(x,y):
                self.assertAlmostEqual(e["time_s"],f["time_s"],places=12)

    def test_declared_phase_and_dropout(self):
        m=Motion(0.,1200.,0.,.3)
        base=channels(m)
        lost=channels(m,available=(True,False))
        self.assertEqual(base[0],lost[0])
        self.assertEqual(lost[1]["source"],"MODEL_PICKUP_UNAVAILABLE")
        self.assertIsNone(lost[1]["model_tooth_passages"])
        self.assertEqual(lost[1]["dme_cylinders"],list(range(7,13)))
        unknown=channels(m,phases=None)
        for x in unknown:
            self.assertEqual(x["source"],"MODEL_PHASE_NOT_DECLARED")
            self.assertIsNone(x["model_tooth_passages"])
            self.assertIsNone(x["model_slot0_deg"])
        still=channels(Motion(0.,0.,0.,.1))
        self.assertEqual([x["model_tooth_passages"] for x in still],[[],[]])
        self.assertEqual([x["native_tooth_passages"] for x in still],[None,None])

    def test_bench_trace_source_invariant(self):
        b=Bench("M70B50",Mode.MODEL_ONLY,"test-actual",wheel_phase_deg=(0.,60.))
        previous=0.
        for i in range(100):
            f=b.step(.01,Controls(pedal=.23,starter_nm=95.,crank_pickup_available=(True,i<50)),fixture_reply)
            model=f["crank_reference_model"]
            self.assertEqual((model["run_id"],model["seq"]),(f["run_id"],f["seq"]))
            self.assertAlmostEqual(model["angle_begin_deg"],previous)
            self.assertAlmostEqual(model["angle_end_deg"],f["crank_deg"])
            previous=f["crank_deg"]
            self.assertAlmostEqual(model["window_begin_s"],i*.01)
            for j,ch in enumerate(model["channels"]):
                events=ch["model_tooth_passages"]
                if j==1 and i>=50:
                    self.assertIsNone(events)
                else:
                    self.assertTrue(all(model["window_begin_s"]<=e["time_s"]<=model["window_end_s"] for e in events))
                self.assertIsNone(ch["native_tooth_passages"])
                self.assertIsNone(ch["native_sync"])
            self.assertEqual(f["native_engine"],"NOT_RUN")
        self.assertGreater(f["rpm"],200)
        for _ in range(60):
            f=b.step(.01,Controls(brake_nm=450.),None)
        self.assertEqual(f["rpm"],0.)
        self.assertEqual([ch["model_tooth_passages"] for ch in f["crank_reference_model"]["channels"]],[[],[]])

    def test_native_and_s70_never_generate_signals(self):
        for profile,mode,reason in (("M70B50",Mode.NATIVE_BLOCKED,"NATIVE_UNAVAILABLE"),
                                    ("S70B56",Mode.MODEL_ONLY,"S70_GEOMETRY_UNCONFIRMED")):
            b=Bench(profile,mode,"isolated",wheel_phase_deg=(0.,60.))
            f=b.step(.02,Controls(starter_nm=100.),fixture_reply)
            self.assertTrue(f["rpm"]>0.)
            for ch in f["crank_reference_model"]["channels"]:
                self.assertEqual(ch["source"],reason)
                self.assertIsNone(ch["model_slot0_deg"])
                self.assertIsNone(ch["model_tooth_passages"])
                self.assertIsNone(ch["cpu_address"])

    def test_bad_phase_and_input_rejected_without_step(self):
        for phase in ((),(0.,0.),(0.,360.),(-1.,60.),(0.,float("nan")),(False,60.),[0.,60.]):
            with self.subTest(phase=phase),self.assertRaises(ValueError):
                Bench("M70B50",Mode.MODEL_ONLY,"invalid",wheel_phase_deg=phase)
        with self.assertRaises(ValueError): Bench("M70B50",Mode.MODEL_ONLY,123,wheel_phase_deg=(0.,60.))
        b=Bench("M70B50",Mode.MODEL_ONLY,"test",wheel_phase_deg=(0.,60.))
        for enabled in ((True,), (True,1), [True,False]):
            with self.assertRaises(ValueError):
                b.step(.01,Controls(crank_pickup_available=enabled),fixture_reply)
        self.assertEqual(b.seq,0)
        self.assertEqual(b.elapsed_s,0.)
        with self.assertRaises(ValueError): Motion(0.,-1.,0.,.1)

    def test_cli_real_model_entry(self):
        p=Path(__file__).with_name("trace_crank.py")
        rows=[json.loads(s) for s in subprocess.check_output(
            [sys.executable,str(p),"--run-id","cli-test","--bank1-phase","0","--bank2-phase","60"],text=True).splitlines()]
        self.assertEqual(len(rows),280)
        self.assertTrue(all(r["run_id"]=="cli-test" and r["seq"]==i+1 for i,r in enumerate(rows)))
        self.assertTrue(all(r["native_engine"]=="NOT_RUN" for r in rows))
        self.assertTrue(all(r["channels"][1]["model_tooth_passages"] is None for r in rows[130:170]))
        self.assertTrue(any(r["channels"][0]["model_tooth_passages"] for r in rows[130:170]))
        self.assertTrue(any(r["channels"][1]["model_tooth_passages"] for r in rows[170:210]))
        self.assertTrue(all(ch["model_tooth_passages"]==[] for ch in rows[-1]["channels"]))
        self.assertEqual(rows[-1]["angle_begin_deg"],rows[-1]["angle_end_deg"])


if __name__=="__main__":
    unittest.main()
