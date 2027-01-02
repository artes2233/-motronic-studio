import unittest
from math import exp
from m173_ignition_windows import Event, inspect, linear_primary_a

def frame(t):
    return [Event("A",t,"release",1),Event("A",t+6,"P44_read",1),
            Event("A",t+8,"P32_edge",1),Event("A",t+9,"P32_edge",0)]

class TestWindows(unittest.TestCase):
    def test_tail(self):
        x = inspect("A",[Event("A",0,"P32_edge",0)] + frame(1)+frame(21)+frame(41),25,53)
        self.assertEqual([p.read_us for p in x],[7,27])
        self.assertEqual(x[-1].delay_us,6)
    def test_no_motion(self):
        self.assertEqual(inspect("A",[],15,22),[])
    def test_incomplete_or_ambiguous(self):
        a=frame(1)
        for bad in [a[:-1], a[:1]+a[2:]+frame(20), a[:2]+frame(20),
                    a[1:],a+a, a[::-1],a[:2]+[Event("B",9,"P32_edge",1)]+a[3:],
                    a+[Event("A",11,"P44_read",0)], a+[Event("A",50,"release",1)],
                    a[:2]+[Event("A",9,"P32_edge",0)]+a[3:]]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                inspect("A",bad,25,50)
    def test_current(self):
        self.assertIsNone(linear_primary_a(10,12,0.6,None))
        self.assertAlmostEqual(linear_primary_a(10000,12,0.6,6),20*(1-exp(-1)))
        self.assertEqual(linear_primary_a(0,12,0.6,6),0)
        for invalid in [0,-1,float('nan'),float('inf')]:
            with self.assertRaises(ValueError):
                linear_primary_a(10,12,0.6,invalid)

if __name__ == '__main__':
    unittest.main()
