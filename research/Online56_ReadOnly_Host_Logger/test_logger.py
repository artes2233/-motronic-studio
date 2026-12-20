import contextlib,io,json,shutil,tempfile,unittest
from pathlib import Path
from replay_logger import replay,main
D=Path(__file__).with_name('captures')

class Test(unittest.TestCase):
 def test_exact_capture_and_public_journal(self):
  for name in ('high','low'):
   with self.subTest(name=name):
    rec=[];summary=replay(D/name,rec.append)
    self.assertEqual((summary['per_epoch'],summary['tester_tx_verified']),([127,6],1610))
    self.assertFalse(summary['hardware_tested'])
    self.assertTrue(all(a['ticks']<=b['ticks'] for a,b in zip(rec,rec[1:])))
    self.assertEqual({r['clock'] for r in rec},{'archive_vm_tick'})
    events=[r for r in rec if r['type']!='sample']
    self.assertEqual([(r['type'],r['epoch']) for r in events],
        [('session_start',1),('session_end',1),('session_start',2),('session_end',2)])
    self.assertEqual(events[1]['reason'],'native_peer_close')
    self.assertLess(events[1]['local_tx_stop_ticks'],events[1]['ticks'])
    self.assertEqual(events[-1]['reason'],'capture_end_peer_close_unobserved')
    q=next(r for r in rec if r.get('key')=='hlm_adc0' and r['epoch']==2)
    self.assertEqual((q['payload_hex'],q['values']['adc0']['value']),('0309',777))
    self.assertEqual((q['values']['hlm_display']['encoding'],q['values']['hlm_display']['unit']),('exact_decimal_string','V'))
    road=next(r for r in rec if r.get('key')=='road_count_0842')
    self.assertEqual(set(road['values']),{'speed_count','adc6_norm_neighbor','quality'})
    for epoch in (1,2):
     f=next(r for r in rec if r.get('key')=='flag_byte_009e' and r['epoch']==epoch)
     self.assertIsNone(f['values']['observed_xor']['value'])
     self.assertIn('NOT_A_PHYSICAL_PIN_LABEL',f['values']['quality']['value'])
 def test_tamper_and_existing_output_are_not_published(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp);out=p/'session.jsonl';capture=p/'tampered'
   shutil.copytree(D/'high',capture)
   f=capture/'client.csv';s=f.read_text()
   pos=s.index(';7e;')
   f.write_text(s[:pos]+s[pos:].replace(';7e;',';7f;',1))
   with contextlib.redirect_stderr(io.StringIO()) as err:
    self.assertEqual(main(['--capture',str(capture),'-o',str(out)]),1)
    self.assertEqual(json.loads(err.getvalue())['status'],'FAIL')
   self.assertFalse(out.exists())
   with contextlib.redirect_stderr(io.StringIO()):
    self.assertEqual(main(['--capture',str(D/'high'),'-o',str(out)]),0)
    prev=out.read_bytes()
    self.assertEqual(main(['--capture',str(D/'low'),'-o',str(out)]),1)
   self.assertEqual(out.read_bytes(),prev)
   self.assertEqual(len(prev.splitlines()),137)

if __name__=='__main__':unittest.main(verbosity=2)
