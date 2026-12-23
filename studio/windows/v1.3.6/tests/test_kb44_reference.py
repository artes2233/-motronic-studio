"""UI and evidence tests for exported KB44 reference. No access to an ECU."""
from pathlib import Path
import os, sys, hashlib, csv, io, importlib.util, shutil, unittest
from playwright.sync_api import sync_playwright
REF=Path(__file__).resolve().parents[1]/'ref'
s=importlib.util.spec_from_file_location('kb44gen', REF/'build_reference.py');g=importlib.util.module_from_spec(s);s.loader.exec_module(g)
class Source(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  base=Path(os.environ['KB44_SOURCE_ROOT']) if 'KB44_SOURCE_ROOT' in os.environ else REF.parents[3]
  cls.cat=g.pin(base,next(iter(g.PINS)))
  cls.matrix=g.pin(base,'docs/verification/KB44-XDF-951.csv')
 def test_pinned_objects_generate_shipped_export(self):
  rows=g.combine(self.cat,self.matrix);self.assertEqual(len(rows),99)
  self.assertEqual((REF/'kb44-951.html').read_bytes(),g.render(rows,(REF/'layout.html.in').read_text(encoding='utf8')).encode())
 def test_duplicate_drop_and_wrong_body_fail_closed(self):
  ls=self.matrix.splitlines()
  for bad in ([*ls,ls[1]],ls[:-1],[l.replace('"F84C";','"F84D";') for l in ls]):
   with self.subTest():
    with self.assertRaises(ValueError):g.combine(self.cat,'\n'.join(bad))
 def test_untrusted_labels_render_as_text_only(self):
  rows=g.combine(self.cat,self.matrix)
  a,b,o,d,c,r=rows[0]; rows[0]=(a,b,o,d,[('XDF','<b onclick="example()">rpm</b>')],r)
  html=g.render(rows,'<!--ROWS-->');self.assertIn('&lt;b onclick=',html);self.assertNotIn('<b onclick=',html)
class Browser(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.p=sync_playwright().start();cls.browser=cls.p.chromium.launch(executable_path=os.environ.get('CHROME') or shutil.which('chromium'),headless=True)
  cls.version=cls.browser.version
 @classmethod
 def tearDownClass(cls):cls.browser.close();cls.p.stop()
 def setUp(self):
  self.page=self.browser.new_page();self.events=[];self.page.on('request',lambda req:self.events.append(req.url))
  self.page.goto((REF/'kb44-951.html').as_uri())
 def tearDown(self):self.page.close()
 def test_all_99_readonly_no_network(self):
  p=self.page;self.assertEqual(p.locator('article:visible').count(),99)
  self.assertEqual(p.locator('article input,article button,article [contenteditable],article select,article textarea').count(),0)
  self.assertTrue(all(u.startswith('file:') for u in self.events));self.assertEqual(p.locator('.units').all_text_contents(),['Не установлены.']*99)
 def test_f838_candidate_separate_from_digital_and_units(self):
  p=self.page;p.locator('#q').fill('EVAP');r=p.locator('#mF838');self.assertTrue(r.is_visible())
  self.assertIn('EVAP',r.locator('.candidates').inner_text());self.assertNotIn('EVAP',r.locator('.digital').inner_text());self.assertIn('255 → 111 RAW',r.locator('.digital').inner_text())
  self.assertIn('не изменились',r.locator('.digital').inner_text());self.assertEqual(r.locator('.units').inner_text(),'Не установлены.')
 def test_f8c4_retained_while_xdf_absent(self):
  p=self.page;p.locator('#kind').select_option('none')
  self.assertEqual(p.locator('article:visible').count(),1);self.assertEqual(p.locator('article:visible').get_attribute('id'),'mF8C4')
  self.assertIn('накоплении',p.locator('#mF8C4 .digital').inner_text())
 def test_lab_values_never_become_physical_scale(self):
  p=self.page;p.locator('#q').fill('0xF425');r=p.locator('#mF425')
  self.assertEqual(p.locator('article:visible').count(),1);self.assertIn('0.75',r.locator('.candidates').inner_text());self.assertIn('не конечный угол',r.locator('.digital').inner_text());self.assertNotIn('°',r.locator('.units').inner_text())
  p.locator('#q').fill('F043');self.assertIn('в расчёт впрыска',p.locator('#mF043 .digital').inner_text())
 def test_search_reset_no_stale_selection(self):
  p=self.page;p.locator('#kind').select_option('role');self.assertEqual(p.locator('article:visible').count(),8)
  p.locator('#q').fill('нет-такой-метки');self.assertEqual(p.locator('article:visible').count(),0);self.assertTrue(p.locator('#empty').is_visible())
  p.locator('#clear').click();self.assertEqual(p.locator('article:visible').count(),99);self.assertFalse(p.locator('#empty').is_visible())
if __name__=='__main__':unittest.main(verbosity=2)
