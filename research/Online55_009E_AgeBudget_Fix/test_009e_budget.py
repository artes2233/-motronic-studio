"""Independent regression on exact Online55 modules and fake ADS."""
import unittest
from quality009e import Monitor009e
import test_integrated_1554
from test_quality009e import KEY
from ownership import Mode

class BudgetCases(unittest.TestCase):
 def setup_samples(self):
  b=test_integrated_1554.Test().init();l=b.boot(Mode.ONLINE_READ_ONLY);m=Monitor009e(b.m,l)
  def response(raw):
   t=b.link.not_before;b.b.t=t;assert b.m.ask(l,t,KEY)
   req=b.link.core.request
   for x in (*(v^255 for v in req[:-1]),4,req[1]+1,0xfe,raw,3):
    t+=8000;b.at(t,'byte',x)
   return t
  t0=response(0xf8);assert m.read(t0,max_age=200000).observed_changed_mask is None
  t1=response(0x38)
  return b,m,t0,t1
 def test_wide_to_tight_to_wide_same_identity(self):
  b,m,t0,t1=self.setup_samples();gap=t1-t0;sent=len(b.b.all)
  self.assertEqual(m.read(t1,max_age=gap).observed_changed_mask,192)
  v=m.read(t1,max_age=gap-1)
  self.assertEqual((v.state,v.raw,v.observed_changed_mask),('FRESH',56,None))
  self.assertEqual(m.read(t1,max_age=gap).observed_changed_mask,192)
  self.assertEqual(len(b.b.all),sent)
 def test_tight_to_wide_and_stale_break_is_permanent(self):
  b,m,t0,t1=self.setup_samples();gap=t1-t0
  self.assertIsNone(m.read(t1,max_age=0).observed_changed_mask)
  self.assertEqual(m.read(t1,max_age=gap).observed_changed_mask,192)
  self.assertEqual(m.read(t1+1,max_age=0).state,'STALE')
  self.assertIsNone(m.read(t1+1,max_age=gap).observed_changed_mask)
if __name__=='__main__':unittest.main(verbosity=2)
