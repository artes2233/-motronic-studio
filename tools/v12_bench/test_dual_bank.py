from dual_bank import (BANKS, INJECTOR_GROUPS, PHASE_ORDER, CYLINDER_ID, PROFILES, Bench, Mode, Controls, BankReply, CylinderWork, fixture_reply)
import unittest
from math import isclose

class V12Tests(unittest.TestCase):
    def bench(self,name="M70B50",mode=Mode.MODEL_ONLY,balance=True):
        return Bench(name,mode,"test-run",balancing=balance)
    def run_model(self,b,ctrl,provider=fixture_reply,n=300):
        for _ in range(n): f=b.step(.01,ctrl,provider)
        return f
    def test_documented_topology(self):
        self.assertEqual(set(BANKS[0])|set(BANKS[1]),set(range(1,13)))
        self.assertEqual([c for c in PHASE_ORDER if c in BANKS[0]],[1,5,3,6,2,4])
        self.assertEqual([c for c in PHASE_ORDER if c in BANKS[1]],[7,11,9,12,8,10])
        self.assertEqual(INJECTOR_GROUPS[0],((1,3,5),(2,4,6)))
        self.assertEqual(INJECTOR_GROUPS[1],((7,9,11),(8,10,12)))
        self.assertEqual(CYLINDER_ID,(6,12))
    def test_shared_crank_and_six_outputs_per_bank(self):
        for name in PROFILES:
            with self.subTest(profile=name):
                b=self.bench(name)
                ctrl=Controls(pedal=.23,starter_nm=95.)
                f=self.run_model(b,ctrl,n=60)
                self.assertGreater(f["rpm"],200)
                f=self.run_model(b,Controls(pedal=.23,brake_nm=15.),n=150)
                self.assertEqual(f["engine_state"],"MODEL_TWO_BANK_WORK")
                self.assertEqual(f["native_engine"],"NOT_RUN")
                self.assertGreater(f["rpm"],100)
                sa,sb=f["sensors"]
                self.assertEqual((sa.run_id,sa.seq,sa.crank_deg,sa.crank_rpm),
                                 (sb.run_id,sb.seq,sb.crank_deg,sb.crank_rpm))
                self.assertAlmostEqual(f["banks"][0]["torque_nm"],f["banks"][1]["torque_nm"],places=9)
                self.assertEqual([x["cylinder"] for x in f["cylinder_outputs"]],list(range(1,13)))
                self.assertEqual([x["bank"] for x in f["cylinder_outputs"]],[1]*6+[2]*6)
                self.assertNotEqual(f["rpm"],0)
    def test_phase_continuity_and_reference_ownership(self):
        b=self.bench()
        seen=[]; refs=[]
        for n in range(350):
            f=b.step(.01,Controls(pedal=.23,starter_nm=95. if n<40 else 0.,brake_nm=5.),fixture_reply)
            seen.extend(f["phase_events"]); refs.extend(f["model_phase_references"])
        self.assertGreater(len(seen),12)
        self.assertTrue(all(y[0]-x[0]==60 for x,y in zip(seen,seen[1:])))
        self.assertTrue(all(c==PHASE_ORDER[(angle//60)%12] for angle,c in seen))
        self.assertEqual({r["cylinder"] for r in refs},{6,12})
        self.assertTrue(all(r["source"]=="MODEL_FIXTURE_REFERENCE" for r in refs))
    def test_balance_asymmetric_intake(self):
        vals=[]
        for balance in (False,True):
            b=self.bench(balance=balance)
            f=self.run_model(b,Controls(pedal=.27,starter_nm=85.),n=60)
            f=self.run_model(b,Controls(pedal=.27,brake_nm=25.,intake_factor=(1.,.8)),n=250)
            a,c=f["sensors"]
            imbalance=abs(a.airflow_kg_s-c.airflow_kg_s)/(a.airflow_kg_s+c.airflow_kg_s)
            vals.append(imbalance)
            self.assertEqual(f["native_engine"],"NOT_RUN")
            if balance: self.assertGreater(c.throttle_fraction,a.throttle_fraction)
        self.assertLess(vals[1],vals[0]*.5)
    def test_one_bank_missing_and_wrong_reply(self):
        b=self.bench()
        self.run_model(b,Controls(.25,90),n=70)
        for provider in [
            lambda s: fixture_reply(s) if s.bank==1 else None,
            lambda s: fixture_reply(s) if s.bank==1 else BankReply("other",s.seq,s.bank,fixture_reply(s).outputs),
            lambda s: fixture_reply(s) if s.bank==1 else BankReply(s.run_id,s.seq-1,s.bank,fixture_reply(s).outputs),
            lambda s: fixture_reply(s) if s.bank==1 else BankReply(s.run_id,s.seq,s.bank,tuple(CylinderWork(c,0.,True) for c in BANKS[0])),
            lambda s: fixture_reply(s) if s.bank==1 else BankReply(s.run_id,s.seq,s.bank,fixture_reply(s).outputs,"NATIVE"),
        ]:
            f=b.step(.01,Controls(.25),provider)
            self.assertEqual(f["engine_state"],"MODEL_ONE_BANK_WORK")
            self.assertGreater(f["banks"][0]["torque_nm"],0.)
            self.assertEqual(f["banks"][1]["torque_nm"],0.)
            self.assertEqual(f["banks"][1]["source"],"UNAVAILABLE")
            self.assertTrue(all(x["fuel_kg"] is None and x["spark"] is None for x in f["cylinder_outputs"][6:]))
            self.assertTrue(all(r["cylinder"]!=12 for r in f["model_phase_references"]))
            self.assertEqual(f["native_engine"],"NOT_RUN")
        f=b.step(.01,Controls(.25),lambda s:None)
        self.assertEqual(f["engine_state"],"MODEL_NO_COMBUSTION")
        self.assertEqual(sum(x["torque_nm"] for x in f["banks"]),0.)
        b.close()
        with self.assertRaises(RuntimeError): b.step(.01,Controls(),fixture_reply)
    def test_native_blocked_never_accepts_model_provider(self):
        b=self.bench(mode=Mode.NATIVE_BLOCKED)
        def forbidden(_): self.fail("native path used fixture")
        f=self.run_model(b,Controls(.8,100),forbidden,n=40)
        self.assertGreater(f["rpm"],0.) # starter-only mechanical motion
        self.assertEqual(f["engine_state"],"NATIVE_ENGINE_NOT_RUN")
        self.assertEqual(f["eml_status"],"UNAVAILABLE")
        self.assertEqual(sum(x["torque_nm"] for x in f["banks"]),0.)
        self.assertTrue(all(x["fuel_kg"] is None for x in f["cylinder_outputs"]))
        self.assertEqual(f["model_phase_references"],[])
        f=self.run_model(b,Controls(),forbidden,n=350)
        self.assertEqual(f["rpm"],0.)
        self.assertEqual(f["native_engine"],"NOT_RUN")
    def test_model_load_a_b_a(self):
        b=self.bench()
        self.run_model(b,Controls(.25,95.),n=60)
        a=self.run_model(b,Controls(.25,brake_nm=15.),n=900)
        middle=self.run_model(b,Controls(.25,brake_nm=35.),n=900)
        final=self.run_model(b,Controls(.25,brake_nm=15.),n=900)
        self.assertGreater(a["rpm"],middle["rpm"]+300)
        self.assertGreater(final["rpm"],middle["rpm"]+300)
        self.assertLess(abs(a["rpm"]-final["rpm"]),150)
        self.assertTrue(all(x["native_engine"]=="NOT_RUN" for x in (a,middle,final)))
    def test_bad_controls_rejected(self):
        b=self.bench()
        with self.assertRaises(ValueError): b.step(.01,Controls(pedal=float("nan")),fixture_reply)
        self.assertEqual(b.seq,0)
        with self.assertRaises(ValueError): b.step(.1,Controls(),fixture_reply)

if __name__=="__main__": unittest.main()
