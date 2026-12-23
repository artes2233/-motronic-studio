import unittest
from rotor_iac import Rotor
class RotorTests(unittest.TestCase):
 def test_equilibrium(self):
  r=Rotor()
  for _ in range(100): a=r.step(.1,.1,1,0)
  self.assertAlmostEqual(r.rpm,840);self.assertEqual(a[1],126)
 def test_windings(self):
  op,cl=Rotor(),Rotor()
  op.step(.4,0,1,0);cl.step(-.4,0,1,0)
  self.assertGreater(op.position,.5);self.assertLess(cl.position,.5)
  self.assertGreater(op.air_kg_h,cl.air_kg_h);self.assertGreater(op.rpm,cl.rpm)
 def test_inverse(self):
  r=Rotor();r.step(.4,0,-1,0);self.assertLess(r.position,.5)
 def test_open_loop_isolation(self):
  a,b=Rotor(),Rotor()
  for _ in range(25):
   self.assertEqual(a.step(-1,0,0,2.5),b.step(1,0,0,2.5))
  self.assertLess(a.rpm,840)
 def test_no_override_at_different_initial_rpm(self):
  r=Rotor(rpm=900);old=r.rpm
  r.step(0,0,0,0);self.assertLess(r.rpm,old);self.assertGreater(r.rpm,840)
 def test_invalid(self):
  with self.assertRaises(ValueError):Rotor().step(1.1,0,1,0)
if __name__=='__main__':unittest.main()
