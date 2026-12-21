import unittest
from thermal import Heat

class HeatModelTest(unittest.TestCase):
    def test_cold_no_sources(self):
        m = Heat(-20)
        for _ in range(1200):
            m.step(0, 0, 0, .1)
        self.assertEqual(m.t, [-20] * 3)
        self.assertEqual(m.aperture, 0)
        self.assertEqual(m.ledger()['stored'], 0)

    def test_warm_up_has_energy_and_transit_delay(self):
        m = Heat(-20)
        m.step(1400, 280, 150, .1)
        self.assertGreater(m.t[0], m.t[1])
        self.assertEqual(m.t[1], -20)
        for _ in range(2999):
            m.step(1400, 280, 150, .1)
        self.assertGreater(m.t[1], -20)
        q = m.ledger()
        self.assertAlmostEqual(q['residual'], 0., places=5)
        self.assertAlmostEqual(q['q']['fuel'], q['q']['shaft'] + q['q']['wall'] + q['q']['fracMisc'], places=5)

    def test_radiator_and_rejection_sensitivity(self):
        low, high = Heat(-20, .75), Heat(-20, 1.25)
        for _ in range(40000):
            for m in (low, high):
                m.step(1425, 299.25, 150.9, .1) # explicitly synthetic fixed input
        self.assertLess(high.t[1], low.t[1])
        self.assertGreater(high.aperture, 0.)
        self.assertGreater(low.aperture, 0.)
        self.assertGreater(low.ledger()['q']['rad'], 0.)
        for m in (low, high):
            self.assertAlmostEqual(m.ledger()['residual'], 0., places=5)

if __name__ == '__main__':
    unittest.main()
