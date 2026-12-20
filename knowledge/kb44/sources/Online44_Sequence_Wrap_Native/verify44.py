#!/usr/bin/env python3
import bisect,csv,json,pathlib,sys,re
root=pathlib.Path(sys.argv[1])
def rows(d,name):
 with (d/(name+'.csv')).open() as f:return list(csv.DictReader(f,delimiter=';'))
def d(r,k):return int(r[k])
def h(r,k):return int(r[k],16)
def payload(r):return bytes(int(x,16) for x in r['data_hex'].split())
def native(dir,counts):
 rr=rows(dir,'snapshot_read'); ww=rows(dir,'wire')
 ts=[d(r,'sample_stop') for r in ww]
 cc=[r for r in rows(dir,'client') if r['event']=='TX'];cts=[d(r,'cycle') for r in cc]
 raw=[r for r in rows(dir,'native_read') if 0x457c<=h(r,'address')<=0x457d]
 adc=[r for r in rows(dir,'adc_diag' if (dir/'adc_diag.csv').exists() else 'adc_conversions') if h(r,'pc')==0x2b83]
 pmap={0x2b10,0x2b16,0x2b1c,0x2b22,0x2b28}
 dtc=[r for r in rows(dir,'dtc_read') if h(r,'pc') in pmap and h(r,'next')==h(r,'pc')+3]
 assert len(rr)==sum(counts.values()), (dir,len(rr),counts)
 used={}; wraps=[]; obs=[]; dt=[]; prev=0
 for r in rr:
  g=d(r,'epoch'); ord=used.get(g,0)+1; used[g]=ord
  c=h(r,'command'); typ=h(r,'reply'); seq=h(r,'seq'); p=payload(r); end=d(r,'response_cycle')
  assert seq==(ord*2+1)&255 and c==[3,8,7,9][(ord-1)%4],(dir,r,ord)
  j=bisect.bisect_right(ts,end)-1
  assert 0<=end-(d(ww[j],'start')+10*d(ww[j],'bit'))<=240, (r,ww[j])
  f=ww[j-len(p)-3:j+1]; begin=d(f[0],'start')
  assert bytes(d(x,'decoded') for x in f)==bytes([3+len(p),seq,typ])+p+b'\3'
  assert {x['wire_result'] for x in f}=={'OK'}
  k=bisect.bisect_left(cts,begin)
  reqseq=(seq-1)&255
  req=bytes({3:[6,reqseq,3,2,0x45,0x7c,3],8:[4,reqseq,8,0,3],7:[3,reqseq,7,3],9:[3,reqseq,9,3]}[c])
  assert bytes(h(x,'data') for x in cc[k-len(req):k])==req,(g,ord,r)
  delta=begin-(cts[k-1]+11*320);assert delta>=0
  dt.append(delta)
  if ord in (126,127,128,129,254,255,256,257):
   wraps.append({'ordinal':ord,'request':req.hex(),'reply':(bytes([3+len(p),seq,typ])+p+b'\3').hex(),'cycle':end,'first_response_vm':delta})
  if c==3:
   a=[x for x in raw if prev<d(x,'cycle')<=begin]
   assert [h(x,'address') for x in a[-2:]]==[0x457c,0x457d] and bytes(h(x,'value') for x in a[-2:])==p and typ==0xfd,(r,a)
   obs.append((g,ord,'RAW457C',int.from_bytes(p,'little')))
  elif c==8:
   a=[x for x in adc if prev<d(x,'cycle')<=begin]
   assert a and int.from_bytes(p,'big')==d(a[-1],'raw10') and typ==0xfb,(r,a)
   obs.append((g,ord,'ADC0',int.from_bytes(p,'big')))
  else:
   assert (typ,len(p)) in ((0xfc,5),(9,0)),r
   if typ==0xfc:
    a=[x for x in dtc if prev<d(x,'cycle')<=begin]
    assert len(a)==5 and bytes(h(x,'value') for x in a)==p,(r,a)
  prev=end
 assert used==counts
 sm=(dir/'summary.txt').read_text()
 assert all(k in sm for k in ('status=client_done','software_resets=0',' wd=0 ',' overruns=0 ',' collisions=0 ','ROM_check=PASS')),sm
 return {'instructions':int(re.search(r'steps=(\d+)',sm)[1]),'wrap_frames':wraps,'first_byte_range_vm':[min(dt),max(dt)],
         'observations':obs,'result_rows':rr}
result={}
for v in ('b20','b25','cfaf'):
 dir=root/'native'/v
 out=native(dir,{1:260,2:4});rr=out.pop('result_rows')
 life=rows(dir,'lifecycle')
 close=[r for r in life if r['event']=='closed']
 wakes=[r for r in life if r['event']=='wake_accepted']
 assert len(close)==1 and close[0]['pc']=='26b0'
 assert len(wakes)==2 and all(r['pc']=='3048' and h(r,'cd')<h(r,'threshold')==50 for r in wakes)
 cutoff=d(close[0],'cycle')
 tx=[h(x,'data') for x in rows(dir,'client') if x['event']=='TX' and d(x,'cycle')<cutoff]
 assert tx[-4:]==[3,10,6,3]
 assert all({val for ep,_,nm,val in out['observations'] if ep==1 and nm==x}>={a,b,c}
            for x,a,b,c in [('ADC0',111,400,800),('RAW457C',45,321,1415) if v=='b20' else ('RAW457C',58,409,1830)])
 assert [rr[i]['data_hex'] for i in (0,128,256)].count(rr[0]['data_hex'])==3
 out['same_ordinal_mod_128_exact_RAM_reply']=bytes([5,3,0xfd]).hex()+payload(rr[0]).hex()+'03'
 out['clean_close_request']='030a0603';out['epoch2_fresh_first_RAW457C']=int.from_bytes(payload(rr[260]),'little')
 out['native_rejected_old_host_tag_bytes']=sum(r['event']=='old_generation_byte_dropped' for r in life)
 result[v]={'native':out}
 fault=root/'fault'/v; lf=rows(fault,'lifecycle')
 wanted={'first_response_byte_omitted_by_host','host_first_byte_timeout','retry_wait_for_native_wake','retry_native_wake'}
 es={r['event']:d(r,'cycle') for r in lf if r['event'] in wanted}
 assert 'first_response_byte_omitted_by_host' in es and 'host_first_byte_timeout' in es
 assert es['host_first_byte_timeout']>es['first_response_byte_omitted_by_host']
 assert all(d(r,'epoch')!=1 for r in rows(fault,'snapshot_read')), "timed-out first attempt published"
 result[v]['fault']={'events':es,'summary':(fault/'summary.txt').read_text().splitlines()[0]}
 if 'retry_native_wake' in es:
  z=native(fault,{2:4});result[v]['fault']['accepted_after_fresh_wake']=len(z['result_rows'])
print(json.dumps(result,indent=2))
