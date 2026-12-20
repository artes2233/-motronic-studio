"""Isolated numerical checks, no firmware, transport or hardware."""
import unittest,math
from dataclasses import replace
from engine_model_02 import Params,Inputs,State,step

class NumericalTests(unittest.TestCase):
    def test_stop_angle(self):
        s=State(omega_rad_s=.1);p=Params();dt=.01
        end,o=step(s,Inputs(.2,0,0,False),dt,p)
        a=o['net_nm']/p.inertia_kg_m2
        self.assertEqual(end.omega_rad_s,0)
        self.assertAlmostEqual(end.angle_rad,s.omega_rad_s*(-s.omega_rad_s/a)/2,places=14)
    def test_nonstop_angle(self):
        s=State(omega_rad_s=100);end,_=step(s,Inputs(),.01)
        self.assertAlmostEqual(end.angle_rad,(s.omega_rad_s+end.omega_rad_s)/2*.01,places=14)
    def test_rest_angle(self):
        s,o=step(State(),Inputs(combustion_enabled=False),.01)
        self.assertEqual(s.angle_rad,0)
    def test_bad_parameters(self):
        for k,v in [('inertia_kg_m2',0),('inertia_kg_m2',-1),('manifold_tau_s',0),('thermal_capacity_j_k',0),('volumetric_efficiency',-1),('cooling_w_k',-1),('fuel_energy_j_kg',float('nan')),('illustrative_efficiency',1.1),('ambient_c',float('inf'))]:
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):step(State(omega_rad_s=100),Inputs(),.01,replace(Params(),**{k:v}))
    def test_geometry(self):self.assertEqual(Params().displacement_m3,.002494)
    def test_interval(self):
        s=State(time_s=4,omega_rad_s=100);end,o=step(s,Inputs(),.01)
        self.assertEqual(o['interval_start_s'],4);self.assertEqual(o['interval_end_s'],end.time_s)
    def test_reproducibility(self):
        self.assertEqual(step(State(),Inputs(),.01),step(State(),Inputs(),.01))
    def test_stable_thermal_at_rest(self):
        s,_=step(State(coolant_c=90),Inputs(combustion_enabled=False),.01)
        self.assertTrue(20<s.coolant_c<90)
if __name__=='__main__':unittest.main(verbosity=2)
