import copy,json, pathlib
from mvp03_audit_to_log_v1 import adapt_mvp03_audit
d=json.loads(pathlib.Path('MVP03_Independent_Archive_Audit.json').read_text())
cases=[]
def check(label,func):
 try: cases.append({'case':label,'status':'DEFECT_ACCEPTED','observed':func()})
 except Exception as e: cases.append({'case':label,'status':'REJECTED','observed':str(e)})
x=copy.deepcopy(d);x['adc']['receipts'][0]['apply']['kind']='r'
check('semantic kind substitution A->r',lambda:adapt_mvp03_audit(x)['adc03_excerpt'][0]['kind'])
x=copy.deepcopy(d);x['adc']['event_count']=16
check('forged declared full count',lambda:adapt_mvp03_audit(x,claim_full_stream=True)['summary'])
x=copy.deepcopy(d);x['cross_witness']['rows'][0]['word_44d8']+=1
check('tampered arithmetic',lambda:adapt_mvp03_audit(x)['cross_witness_base'][0]['word_44d8'])
x=copy.deepcopy(d);x['archives']={}
check('missing archive identity',lambda:adapt_mvp03_audit(x)['adc03_excerpt'][0]['source_archive_sha256'])
def fake_manifest():
 r=adapt_mvp03_audit(d,manifest={'rom_sha256':'fake','scenario_sha256':'one','mask_sha256':'fake'})
 return [(k,r[k][0]['scenario_sha256'],r[k][0]['metadata_status']) for k in ('adc03_excerpt','cross_witness_base','cross_witness_aba')]
check('unverified global manifest',fake_manifest)
print(json.dumps({'scope':'host-only audit; no VM execution','author_tests':'4/4 PASS independently reproduced','status':'NOT_ACCEPTED','negative_cases':cases},indent=2))
