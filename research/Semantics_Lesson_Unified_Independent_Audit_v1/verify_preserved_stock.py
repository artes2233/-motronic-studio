#!/usr/bin/env python3
"""Read-only check of the semantic HTML's existing stock regression and API split."""
import argparse, ast, csv, gzip, hashlib, importlib, io, json, re, sys, zipfile
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
def need(ok,reason):
    if not ok:raise AssertionError(reason)
def sha(b):return hashlib.sha256(b).hexdigest()
PIN={
 'capture.zip':'f77990238a916d6f3eae2bc22be5c5f8bf3c2a4279d90c07ac453602792734aa',
 'receipt.json':'c5263ced54e2a1d122f57d8919da04dffc632f912dae3f58b7714154aab98cf8',
 'witness.json':'5f195de50864883dc2531244d419414f752b725e64e4ee91ce589de8f2c4f84d'}
def read(p,s):
    b=p.read_bytes();need(sha(b)==s,'SOURCE_PIN '+p.name);return b
def inspect_stock(p):
    fs={n:read(p/n,h) for n,h in PIN.items()}
    r=json.loads(fs['receipt.json']); w=json.loads(fs['witness.json'])
    with zipfile.ZipFile(io.BytesIO(fs['capture.zip'])) as z:
        need(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'ZIP')
        mb=z.read('manifest.json');m=json.loads(mb)
        need(set(z.namelist())=={'manifest.json',*m['files']} and
             all(sha(z.read(n))==x['sha256'] and z.getinfo(n).file_size==x['bytes'] for n,x in m['files'].items()),'EXACT_MEMBERS')
        need(r==w['receipt'] and r['manifest_sha256']==sha(mb) and r['export_sha256']==sha(fs['capture.zip']),'OUTSIDE_RECEIPT')
        need(m['source_mode']=='FRESH_STOCK_B25_VM' and m['transport']=='NONE' and m['physical_measurement'] is False and
             all(m[k]==r[k] for k in ('job_id','run_id','launcher_nonce')) and m['terminal']==w['terminal'],'PRESERVED_STOCK_RUN')
        x=w['point']
        source=z.read(x['source_member'])
        need(sha(source)==x['source_member_sha256'],'ORIGINAL_CSV_DIGEST')
        rr=list(csv.DictReader(io.StringIO(source.decode()),delimiter=';'))[x['source_line']-2]
        need((rr['seq'],rr['cycle'],rr['pc'],rr['value'])==('10840','2711442','da4e','603')
             and int(rr['address_hex'],16)&7==0 and x['adc_channel']==0,'ADC0_POINT_ORIGIN')
        with gzip.GzipFile(fileobj=io.BytesIO(z.read('native_full_export.jsonl.gz'))) as g:
            for i,b in enumerate(g,1):
                if i==10840:break
            else:raise AssertionError('journal')
        j=json.loads(b)
        need(j['raw']==rr and j['value_raw']==x['value_raw']==603 and j['run_id']==r['run_id'],'SEALED_JOURNAL_NODE')
    return {'archived_stock_capture_sha256':r['export_sha256'],'point_seq':10840,'point_cycle':2711442,
            'RAW_ADC0':603,'input_rows':m['terminal']['input_tape_rows'],'observer_rows':m['terminal']['observer_events']}
def lesson_http_split(d):
    d=d.resolve()
    h='2fa50db3109ad94edc12d063e31fe368a7dcd8b9128d3147912fdb5cbb26bbb6'
    src=read(d/'serve_with_f20a_lesson.py',h)
    read(d/'START_RU.html','d5225fd0754adece20ae2722fd629d6ad1f4638e30c79ed60e01012f3891532b')
    read(d/'fresh_bridge.py','2a223eec873f9fb393201a05a0449848e49d4cc0b12b6c153367f212ba11fe32')
    read(d/'f20a_lesson.py','fd916af8d4adbc3caa8de0d7e602e12ebceb046023e3cd16914220939f193bce')
    worker='ccdd7761bd94b1a430c5d22aa7ac3ba4156a0273ab73e37d56ba2d9ebcef8416'
    read(d/'observer',worker)
    tree=ast.parse(src)
    calls=[x for x in ast.walk(tree) if isinstance(x,ast.Call) and isinstance(x.func,ast.Name) and x.func.id=='LocalServer']
    need(len(calls)==1 and calls[0].args[0].elts[0].value=='127.0.0.1','SINGLE_LOOPBACK_LISTENER')
    sys.path.insert(0,str(d))
    V=importlib.import_module('serve_with_f20a_lesson')
    need(Path(V.__file__).resolve()==d/'serve_with_f20a_lesson.py' and
         V.f20a_lesson.ROM_SHA==V.fresh_bridge.ROM_SHA and V.f20a_lesson.MASK_SHA==V.fresh_bridge.MASK_SHA and V.fresh_bridge.WORKER_SHA==worker,
         'EXACT_STOCK_PROFILE_PRESERVED')
    need(len(V.LESSON_ROUTES)==4 and len(V.FRESH_ROUTES)==5 and not set(V.LESSON_ROUTES)&set(V.FRESH_ROUTES),'EXACT_ROUTES')
    calls=[]
    # This lesson uses the real early validation with a sentinel before any VM or file action.
    lesson=V.f20a_lesson.Lesson.__new__(V.f20a_lesson.Lesson)
    lesson.used=set()
    lesson.ensure_inputs=lambda: (_ for _ in ()).throw(AssertionError('unexpected effect'))
    lesson.close=lambda:calls.append('lesson.close')
    fresh=SimpleNamespace(close=lambda:calls.append('fresh.close'),request=lambda n,p:(calls.append('fresh.'+n) or {'ok':True}))
    server=SimpleNamespace(host='127.0.0.1:6921',token='A'*43,fresh=fresh,lesson=lesson)
    def req(path,body,origin='http://127.0.0.1:6921'):
        payload=json.dumps(body).encode(); H=V.Handler.__new__(V.Handler)
        H.client_address=('127.0.0.1',2020);H.server=server;H.path=path;H.rfile=io.BytesIO(payload)
        hdr=H.headers=Message()
        for k,v in {'Host':server.host,'Origin':origin,'X-Bench-Token':server.token,'Content-Type':'application/json',
                    'Content-Length':str(len(payload)),'Sec-Fetch-Site':'same-origin'}.items():hdr.add_header(k,v)
        out=[];H.send_data=lambda s,b,*a:out.append((s,json.loads(b)))
        H.do_POST()
        need(len(out)==1,'HTTP_HANDOFF')
        return out[0][0]
    invalid={**V.f20a_lesson.BASE_REQ,'request_nonce':'a'*32,'address':0xf22d}
    need(req('/api/mvp03/f20a-lesson/run',invalid)==409 and calls==[],'INVALID_LESSON_TOUCHES_STOCK')
    need(req('/api/mvp03/f20a-lesson/run',invalid,'http://foreign.invalid')==403 and calls==[],'CROSS_ORIGIN_TOUCHES_STOCK')
    need(req('/api/write',invalid)==404 and calls==[],'unexpected write API')
    need(req('/api/mvp03/window',{'test':'dispatch-only'})==200 and calls==['fresh.window'],'STOCK_WINDOW_WRONG_ROUTE')
    result={'separate_installed_overlay_exact_base':True,'only_listener':'127.0.0.1','approved_lesson_routes':list(V.LESSON_ROUTES),
            'approved_stock_routes':list(V.FRESH_ROUTES),'invalid_or_unauthorized_lesson_did_not_retire_stock':True,
            'independent_no_network_checks':4}
    return result
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stock_regression',type=Path);p.add_argument('lesson_install',type=Path);a=p.parse_args()
    result={'scope':'ACTUAL_STOCK_CAPTURE_AND_EXACT_LESSON_HTTP_HANDLER_STUB_NO_VM',
            'stock_after_semantic_overlay':inspect_stock(a.stock_regression),
            'lesson_server_split':lesson_http_split(a.lesson_install)}
    print(json.dumps(result,indent=2,sort_keys=True))
if __name__=='__main__':main()
