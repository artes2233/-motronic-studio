from html.parser import HTMLParser
import hashlib,json,tempfile,unittest
from pathlib import Path
from motronic_view import load,render,spans,number
ROOT=Path(__file__).parent
class Tags(HTMLParser):
 def __init__(self):
  super().__init__();self.attrs=[];self.tags=[]
 def handle_starttag(self,tag,attrs):
  self.tags.append(tag);self.attrs.extend(attrs)
class Test(unittest.TestCase):
 def test_actual_two_journals(self):
  for case in ('high','low'):
   with self.subTest(case=case):
    d=ROOT/(case+'.jsonl')
    events,r,provenance,sha=load(d)
    self.assertEqual((len(r),len(events),sha),(133,4,hashlib.sha256(d.read_bytes()).hexdigest()))
    self.assertEqual([x['samples'] for x in events if x['type']=='session_end'],[127,6])
    self.assertEqual(provenance[2],'p05_cap127_b25_'+case)
    a=next(x for x in r if x['epoch']==2 and x['key']=='hlm_adc0')
    self.assertEqual((a['payload_hex'],a['values']['adc0']['value']),('0309',777))
    data=render((events,r,provenance,sha),10_000_000)
    parsed=Tags();parsed.feed(data)
    self.assertEqual((parsed.tags.count('svg'),parsed.tags.count('tr')),(6,134))
    self.assertNotIn('script',parsed.tags)
    self.assertIn('«мс» нагрузки не означает длительность впрыска',data)
    self.assertIn('Значения в кг/ч не рассчитываются',data)
    self.assertIn('закрытие со стороны ЭБУ не наблюдалось',data)
    points=[(x['ticks'],x['epoch'],number(x['values']['hlm_display'])) for x in r if 'hlm_display' in x['values']]
    # No joining across epochs, even when gap tolerance is larger than entire trace.
    self.assertEqual([{x[1] for x in g} for g in spans(points,10**15)],[{1},{2}])
    self.assertGreater(len(spans(points,1)),2)
 def test_truncated_mixed_and_escaped(self):
  rows=(ROOT/'high.jsonl').read_text().splitlines()
  with tempfile.TemporaryDirectory() as tmp:
   d=Path(tmp)/'journal.jsonl'
   d.write_text('\n'.join(rows[:-1])+'\n')
   with self.assertRaisesRegex(ValueError,'неполон'):load(d)
   mixed=rows.copy();mixed[1]=(ROOT/'low.jsonl').read_text().splitlines()[1]
   d.write_text('\n'.join(mixed)+'\n')
   with self.assertRaisesRegex(ValueError,'Смешаны'):load(d)
   injected=rows.copy();r=json.loads(injected[1]);r['key']='<script>alert(1)</script>'
   injected[1]=json.dumps(r);d.write_text('\n'.join(injected)+'\n')
   rendered=render(load(d),10**7)
   self.assertNotIn('<script>',rendered)
   self.assertIn('&lt;script&gt;',rendered)
if __name__=='__main__':unittest.main(verbosity=2)
