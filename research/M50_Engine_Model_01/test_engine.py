import csv, json, math, pathlib, unittest
from engine_model import Params, State, Inputs, step
D=pathlib.Path(__file__).resolve().parent

def trajectory(seconds, dt, policy, initial=State()):
    s=initial; rows=[]
    for i in range(round(seconds/dt)):
        s,o=step(s,policy(i*dt,s),dt)
        rows.append(o)
    return s,rows

def scenario(t,s):
    # Synthetic open-loop inputs, not ECU-derived signals.
    if t<1: return Inputs(.24,0,35,False)
    if t<5: return Inputs(.24,3,0,True)
    if t<8: return Inputs(.50,3,0,True)
    if t<11: return Inputs(.50,15,0,True)
    if t<15: return Inputs(.24,3,0,True)
    return Inputs(.15,0,0,False)

class PlantTests(unittest.TestCase):
    def test_rest_without_starter(self):
        s,_=trajectory(2,.01,lambda t,s: Inputs(.2,0,0,False))
        self.assertEqual(s.rpm,0)
    def test_starter(self):
        s,_=trajectory(1,.01,lambda t,s: Inputs(.2,0,35,False))
        self.assertGreater(s.rpm,0)
    def test_more_air(self):
        initial=State(omega_rad_s=100)
        a,_=trajectory(3,.01,lambda t,s:Inputs(.22,3),initial)
        b,_=trajectory(3,.01,lambda t,s:Inputs(.48,3),initial)
        self.assertGreater(b.rpm,a.rpm)
    def test_load(self):
        initial=State(omega_rad_s=140,filling=.45)
        a,_=trajectory(3,.01,lambda t,s:Inputs(.45,3),initial)
        b,_=trajectory(3,.01,lambda t,s:Inputs(.45,15),initial)
        self.assertLess(b.rpm,a.rpm)
    def test_combustion_off(self):
        s,_=trajectory(10,.01,lambda t,s:Inputs(.2,0,0,False),State(omega_rad_s=150))
        self.assertEqual(s.rpm,0)
    def test_thermal_cools(self):
        s,_=trajectory(10,.01,lambda t,s:Inputs(.2,0,0,False),State(coolant_c=90))
        self.assertLess(s.coolant_c,90)
        self.assertGreater(s.coolant_c,20)
    def test_thermal_heats(self):
        s,_=trajectory(10,.01,lambda t,s:Inputs(.45,0),State(omega_rad_s=100))
        self.assertGreater(s.coolant_c,20)
    def test_reproducible(self):
        self.assertEqual(trajectory(20,.01,scenario),trajectory(20,.01,scenario))
    def test_dt_convergence(self):
        a,_=trajectory(8,.01,scenario);b,_=trajectory(8,.005,scenario)
        self.assertLess(abs(a.rpm-b.rpm),10)
        self.assertLess(abs(a.coolant_c-b.coolant_c),.02)
    def test_bounds_and_monotonic_angle(self):
        _,r=trajectory(20,.01,scenario)
        self.assertTrue(all(0<=x['filling']<=1 and x['rpm']>=0 for x in r))
        self.assertTrue(all(a['angle_rad']<=b['angle_rad'] for a,b in zip(r,r[1:])))
    def test_invalid(self):
        for u,dt in [(Inputs(float('nan')), .01),(Inputs(1.1),.01),(Inputs(.2,-1),.01),(Inputs(),.03),(Inputs(),0)]:
            with self.assertRaises(ValueError):step(State(),u,dt)

if __name__=='__main__':
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(PlantTests)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    s,rows=trajectory(20,.01,scenario)
    with open(D/'scenario.csv','w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    summary={'scope':'synthetic mean-value plant only; no ECU execution or connection','tests_run':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'rows':len(rows),'sample_rpm':{str(t):round(rows[round(t/.01)-1]['rpm'],2) for t in [1,5,8,11,15,20]},'end_coolant_c':round(s.coolant_c,5),'dt_comparison_rpm':{str(dt):trajectory(8,dt,scenario)[0].rpm for dt in [.01,.005]},'parameters':Params().__dict__}
    (D/'result.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2))
    raise SystemExit(not result.wasSuccessful())
