"""Pinned audit-only export. Deliberately no external manifests or direct dict API exposed."""
import hashlib,json,pathlib,tempfile,unittest
import mvp03_audit_to_log_v2 as candidate
EXPECTED=candidate.EXPECTED_AUDIT_SHA256
SRC=pathlib.Path(__file__).with_name('MVP03_Independent_Archive_Audit.json')
KEYS={'adc03_excerpt':16,'cross_witness_base':13,'cross_witness_aba':13}
def project(audit_path):
 raw=pathlib.Path(audit_path).read_bytes()
 if hashlib.sha256(raw).hexdigest()!=EXPECTED: raise ValueError('AUDIT_BYTES_MISMATCH')
 result=candidate.adapt_mvp03_audit(json.loads(raw),input_audit_sha256=EXPECTED)
 for key,count in KEYS.items():
  rows=result[key]
  if len(rows)!=count: raise ValueError('COUNT_MISMATCH')
  for i,row in enumerate(rows,1):
   if row['journal_seq']!=i or row['metadata_status']!='INCOMPLETE_METADATA' or any(row[k] is not None for k in ('rom_sha256','mask_sha256','scenario_sha256')):raise ValueError('OUTPUT_CONTRACT')
   if key=='adc03_excerpt' and (row['is_full_stream'] or row['word_proven'] or row['parent_seq'] is not None):raise ValueError('FALSE_CLAIM')
 return result
def export(path,out):
 result=project(path)
 out=pathlib.Path(out);out.mkdir(exist_ok=False)
 for key in KEYS:
  (out/(key+'.jsonl')).write_text(''.join(json.dumps(r,sort_keys=True)+'\n' for r in result[key]))
 (out/'summary.json').write_text(json.dumps(result['summary'],indent=2)+'\n')
 return result['summary']
class AuditTests(unittest.TestCase):
 def test_original(self):
  result=project(SRC)
  self.assertEqual([len(result[k]) for k in KEYS],list(KEYS.values()))
 def test_mutations_reject_at_file_boundary(self):
  changes=[lambda d:d['adc']['receipts'][0]['apply'].update(kind='r'),lambda d:d['adc'].update(event_count=16),lambda d:d['cross_witness']['rows'][0].update(word_44d8=0),lambda d:d.update(archives={}),lambda d:d['cross_witness']['rows'][0].update(run='aba'),lambda d:d['adc']['receipts'][0]['apply'].update(value='888'),lambda d:d['archives'][candidate.REQUIRED_ARCHIVES[0]].update(sha256='0'*64)]
  with tempfile.TemporaryDirectory() as tmp:
   p=pathlib.Path(tmp)/'tampered.json'
   for mutate in changes:
    data=json.loads(SRC.read_bytes());mutate(data);p.write_text(json.dumps(data))
    with self.assertRaisesRegex(ValueError,'AUDIT_BYTES_MISMATCH'):project(p)
 def test_three_stream_exports(self):
  with tempfile.TemporaryDirectory() as tmp:
   out=pathlib.Path(tmp)/'fresh'
   export(SRC,out)
   for key,n in KEYS.items():self.assertEqual(len((out/(key+'.jsonl')).read_text().splitlines()),n)
   with self.assertRaises(FileExistsError):export(SRC,out)
if __name__=='__main__':unittest.main(verbosity=2)
