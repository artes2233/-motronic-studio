"""Launch the real release entry and use numeric localhost only. No fixture inputs."""
import concurrent.futures as cf
from pathlib import Path
import sys, json, time, threading, subprocess, http.client, platform
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from studio_client import LocalStudio
out=Path(sys.argv[1])
out.mkdir(parents=True,exist_ok=True)
log=(out/'HTTP.jsonl').open('x',encoding='utf-8')
child=subprocess.Popen([sys.executable,'-I','-B',str(ROOT/'serve.py')],stdout=subprocess.PIPE,
                       text=True,encoding='utf-8')
lock=threading.Lock()
counts={}
def call(path,body,expected,label,*,headers=None):
    data=body if isinstance(body,bytes) else json.dumps(body).encode()
    h={'Content-Type':'application/json','X-Studio-Key':ep['key']}
    h.update(headers or {})
    conn=http.client.HTTPConnection(ep['origin'],timeout=4)
    start=time.monotonic_ns()
    try:
        conn.request('POST','/studio/v1/'+path,data,h)
        res=conn.getresponse()
        reply=json.loads(res.read())
        end=time.monotonic_ns()
        assert res.getheader('Cache-Control')=='no-store'
        with lock:
            log.write(json.dumps(dict(label=label,route=path,start_ns=start,end_ns=end,
                       request=data.decode(),http=res.status,response=reply),sort_keys=True)+'\n')
            log.flush()
            counts[res.status]=counts.get(res.status,0)+1
        assert (res.status,reply['status']) in expected,(label,res.status,reply)
        assert reply['native_started'] is False
        if reply['status']=='FRESH_MODEL':
            assert path=='next' and reply['fresh'] is True
            row=reply['sample']
            assert row['run_id']==body['run_id']==reply['run_id']
            assert row['input_rev']==body['revision']==reply['revision']
            assert 0<=reply['age_ns_at_delivery']<=reply['ttl_ns']==1_250_000_000
        else:
            assert reply['fresh'] is False and reply['sample'] is None
        return reply
    finally:
        conn.close()
def check(path,body,code,status,label,**options):
    return call(path,body,{(code,status)},label,**options)
def cursor(run,rev):
    return dict(run_id=run,revision=rev)
def open_one():
    return check('open',{'profile':'model'},201,'OPENING','new run')['run_id']
def first(run):
    return check('next',cursor(run,0),200,'FRESH_MODEL','baseline')['sample']
def queue(run,rev,field,v):
    result=check('input',dict(**cursor(run,rev),field=field,value=v),202,'QUEUED','queue')
    assert result['queue']['applied'] is False and result['revision']==rev+1
    return result['queue']
def ack(run,rev,q):
    a=check('applied',cursor(run,rev),200,'APPLIED','confirm')['receipt']
    assert set(a)=={'accepted_monotonic_ns','applied_monotonic_ns','apply_model_tick','field','value','sequence','run_id'}
    assert 'applied_monotonic_ns' not in q
    assert all(a[k]==q[k] for k in a if k!='applied_monotonic_ns')
    assert a['accepted_monotonic_ns']<=a['applied_monotonic_ns']
    return a
def close(run):
    check('close',dict(run_id=run),200,'CLOSED','close')
    check('state',dict(run_id=run),200,'CLOSED','cleared')
try:
    ep=json.loads(child.stdout.readline())
    print('Actual HTTP server',ep['origin'],platform.system(),platform.machine(),sys.version.split()[0])
    check('open',{'profile':'native'},409,'BLOCKED_NATIVE_PROFILE','native profile blocked')
    check('open',{'profile':'model'},403,'LOCAL_KEY','key required',headers={'X-Studio-Key':'wrong'})
    check('open',{'profile':'model'},403,'LOCAL_ORIGIN','wrong origin',headers={'Origin':'null'})
    check('open',b'{"profile":"native","profile":"model"}',400,'DUPLICATE_KEY','ambiguous profile')
    check('open',{'profile':'archive'},400,'UNKNOWN_PROFILE','archive rejected')
    check('other',{},404,'NO_ROUTE','not an API route')
    r=open_one()
    check('open',{'profile':'model'},409,'ALREADY_OPEN','no replacement run')
    base=first(r)
    assert base['slot']==0 and base['last_apply'] is None
    check('next',cursor(r,0),200,'NO_FRESH','no duplicate baseline')
    for field,v,code,reason in [('air_c',-31,409,'MODEL_INPUT_RANGE_OR_FIELD'),
                               ('load_pct',101,409,'MODEL_INPUT_RANGE_OR_FIELD'),
                               ('load_pct',0,409,'MODEL_INPUT_NO_CHANGE'),
                               ('pedal',15,409,'MODEL_INPUT_RANGE_OR_FIELD'),
                               ('air_c',True,400,'TYPED_INPUT_ONLY'),
                               ('air_c',1.5,400,'TYPED_INPUT_ONLY')]:
        check('input',dict(**cursor(r,0),field=field,value=v),code,reason,'invalid setting')
    check('input',dict(**cursor(r,False),field='air_c',value=1),409,'REVISION_MISMATCH','bool revision')
    check('input',dict(**cursor('foreign',0),field='air_c',value=1),409,'RUN_MISMATCH','wrong run')
    q=queue(r,0,'load_pct',25)
    check('next',cursor(r,1),409,'CONFIRM_APPLICATION_FIRST','ack required')
    check('input',dict(**cursor(r,1),field='air_c',value=8),409,'RESULT_PENDING','no overwrite')
    check('applied',cursor(r,0),409,'REVISION_MISMATCH','previous revision')
    a=ack(r,1,q)
    # At least two newer model slots pass. Only the original first slot may leave.
    time.sleep(.58)
    load=check('next',cursor(r,1),200,'FRESH_MODEL','delayed poll')['sample']
    assert load['last_apply']==a and load['model_sample_tick']==q['apply_model_tick']+2_000_000
    check('next',cursor(r,1),200,'NO_FRESH','duplicate response')
    q=queue(r,1,'air_c',-10)
    a=ack(r,2,q)
    barrier=threading.Barrier(2)
    def race(_):
        barrier.wait(timeout=2)
        return call('next',cursor(r,2),{(200,'FRESH_MODEL'),(200,'NO_FRESH')},'concurrent next')
    with cf.ThreadPoolExecutor(2) as pool:
        ans=list(pool.map(race,range(2)))
    assert sum(x['fresh'] for x in ans)==1
    air=next(x['sample'] for x in ans if x['fresh'])
    assert air['last_apply']==a and air['controls']['load_pct']==25
    assert air['readings']['intake_mux0_raw10']==924 and load['readings']['intake_mux0_raw10']==728
    assert air['model_sample_tick']==q['apply_model_tick']+2_000_000
    check('open',{'profile':'native'},409,'BLOCKED_NATIVE_PROFILE','no switch to native')
    check('state',dict(run_id=r),200,'CONSUMED','state has no retained display')
    close(r)
    check('next',cursor(r,2),409,'SESSION_ENDED','no reading once closed')
    check('close',dict(run_id=r),200,'CLOSED','repeat close after lost reply')
    print('PASS first model run',r,[(s['model_input_tick'],s['model_sample_tick'],s['readings']['engine_rpm_model'],s['readings']['intake_mux0_raw10']) for s in [base,load,air]])
    r2=open_one()
    assert r2!=r
    check('close',dict(run_id=r),409,'RUN_MISMATCH','late close')
    check('next',cursor(r,2),409,'RUN_MISMATCH','foreign old run')
    first(r2)
    q=queue(r2,0,'air_c',5)
    ack(r2,1,q)
    time.sleep(1.4)
    check('next',cursor(r2,1),200,'NO_FRESH','expired first never replaced by later samples')
    q=queue(r2,1,'load_pct',12)
    close(r2)
    time.sleep(.30)
    check('applied',cursor(r2,2),409,'SESSION_ENDED','no late publication')
    r3=open_one()
    first(r3)
    q=queue(r3,0,'load_pct',10)
    ack(r3,1,q)
    close(r3)
    check('next',cursor(r3,1),409,'SESSION_ENDED','close erases confirmed but unread sample')
    print('PASS expiry, repeat, overlap, run isolation, concurrent consumption and close')
    # Public application client against the same live HTTP service, with a new model.
    app=LocalStudio(ep)
    cli=[app.open_model()]
    assert app.sample
    for field,val in [('air_c',-10),('load_pct',25),('air_c',20),('load_pct',0)]:
        confirmed,fresh=app.change(field,val)
        cli.extend([confirmed,fresh])
        assert app.sample['controls'][field]==val
    cli.append(app.close())
    assert app.sample is None and cli[-1]['status']=='CLOSED'
    (out/'client_results.json').write_text(json.dumps(cli,indent=2)+'\n')
    print('PASS client, reverse order, explicit return 20 C/0%, close clears client')
    print('logged HTTP request counts (separate client not counted)',counts)
finally:
    log.close()
    child.terminate()
    child.wait(timeout=3)
