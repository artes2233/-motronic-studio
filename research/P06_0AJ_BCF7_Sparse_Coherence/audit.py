#!/usr/bin/env python3
"""Read-only archived-observation audit. No VM execution or transport."""
import argparse,bisect,collections,csv,hashlib,io,json,pathlib,zipfile
ZIP_SHA='87ad7e33a8ed575811a4f5a6c641c2abc37a485c3100f492a39b3c28154dc689'
PRIOR_SHA='925c1d1388df3d58f940fdbaf82a3911369ca31c9c7f78495219441603e689cf'
ROM={'B20':'e211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44','B25':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822','CFAF':'7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35'}
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(path,expected):
    b=pathlib.Path(path).read_bytes()
    if sha(b)!=expected:raise ValueError('archive SHA mismatch')
    z=zipfile.ZipFile(io.BytesIO(b))
    assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))
    return z
def read(z,path):
    return [dict(r,line=i) for i,r in enumerate(csv.DictReader(io.StringIO(z.read(path).decode()),delimiter=';'),2)]
def state(r):return (int(r['4528'])<<16)|int(r['4526'])
def interp(b,x):
    offsets=list(b[0x78c6:0x78ca]); ys=list(b[0x78ca:0x78ce])
    xs=[256-sum(offsets)]
    for d in offsets[:-1]:xs.append(xs[-1]+d)
    if x<=xs[0]:return ys[0]*256
    for i,hi in enumerate(xs[1:]):
        if x<hi:
            n=256*(x-xs[i])*(ys[i+1]-ys[i]);q=abs(n)//(hi-xs[i])
            return ys[i]*256+(q if n>=0 else -q)
    return ys[-1]*256
def candidates(s,t,k,goal):
    match=[]
    for n in range(256):
        if s==goal:match.append(n)
        d=t-(s>>16)
        s=((s+k*d)&0xffffffff) if d else ((s&0xffff0000)|0x8000)
    return match
def output(s,t,k,n):
    for _ in range(n):
        d=t-(s>>16)
        if d==0:return (s&0xffff0000)|0x8000
        s=(s+k*d)&0xffffffff
    return s
def write_csv(path,rows):
    with path.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def audit(z,p,out):
    checks=0
    for line in z.read('SHA256SUMS').decode().splitlines():
        h,name=line.split(maxsplit=1);name=name.lstrip('*').removeprefix('./')
        assert sha(z.read(name))==h;checks+=1
    prior=p.read('README.md').decode()
    assert 'EA00 coefficient 100; EAFE 218' in prior and '1156 complete call/store' in prior
    report={'source_sha256':ZIP_SHA,'prior_formula_source_sha256':PRIOR_SHA,'manifest_checks':checks,'scope':'VERIFIED_HOST archive consistency; fitted count not direct observation','runs':{},'negative_checks':{},'vm_executions':0}
    evidence=[]; inside=[]
    for var,rh in ROM.items():
        b=z.read(var+'.bin');assert sha(b)==rh
        assert b[0x135e:0x1382].hex()=='a04854a301264550a301284552b36be50056b301764557ef7f29c301264550c301284552'
        assert b[0x3cf7:0x3d2b].hex()=='b18054985700df0fac565a48525458d307d914a1008050f003586c5a58685850a85a52e057e2f06c5a58645850a45a52e057d5f0'
        assert b[0x6ae5]==100 and b[0x6be3]==218
        for profile in ('control','temperature'):
            run=var+'/'+profile; mp=run+'/maps.csv';tp=run+'/trace.csv'
            m=read(z,mp);tr=read(z,tp);mh=sha(z.read(mp));th=sha(z.read(tp))
            ts=[int(r['cycles']) for r in tr];assert ts==sorted(set(ts))
            f=[r for r in m if r['pc'].lower() in ('935e','937d')]
            assert len(f)%2==0
            stats=collections.Counter(); first=None
            for j in range(0,len(f),2):
                x,y=f[j:j+2];assert x['kind']=='table_read_f8c4' and y['kind']=='filter_store_4528'
                t,u=int(x['cycle']),int(y['cycle']);assert t<u
                last=int(f[j-1]['cycle']) if j else -1
                nxt=int(f[j+2]['cycle']) if j+2<len(f) else ts[-1]+1
                l,h=bisect.bisect_left(ts,t),bisect.bisect_right(ts,u)
                assert l>0 and h<len(tr)
                pre,post=tr[l-1],tr[h]
                assert last<int(pre['cycles'])<t<u<int(post['cycles'])<nxt
                assert int(post['4528'])==int(y['consumer_before_or_after'])
                if j:assert int(pre['4528'])==int(f[j-1]['consumer_before_or_after'])
                # Between map transaction windows, all snapshots agree with the selected endpoints.
                assert all(state(r)==state(pre) for r in tr[bisect.bisect_right(ts,last):l])
                assert all(state(r)==state(post) for r in tr[h:bisect.bisect_left(ts,nxt)])
                q=int(x['result_q8_8']);assert q==int(x['consumer_before_or_after'])==int(y['result_q8_8'])
                assert interp(b,int(x['axis_c9']))==q
                s,v=state(pre),state(post);target=(q&0xff00)|128
                c=candidates(s,target,218,v);alt=candidates(s,target,100,v)
                assert len(c)==1 and c[0]<=2
                n=c[0];assert output(s,target,218,n)==v
                # closed expressions for observed n=0,1,2, separate from candidate loop
                d=target-(s>>16);one=(s+218*d)&0xffffffff if d else (s&0xffff0000)|32768
                two=(one+218*(target-(one>>16)))&0xffffffff if d and target!=(one>>16) else (one&0xffff0000)|32768
                assert (s,one,two)[n]==v
                assert bool(alt)==(n==0)
                stats['calls']+=1;stats['n'+str(n)]+=1;stats['gain100_matches']+=bool(alt)
                stats['wrong_n_accepted']+=any(output(s,target,218,i)==v for i in range(3) if i!=n)
                stats['swapped_word_matches']+=bool(candidates(((s&65535)<<16)|(s>>16),target,218,((v&65535)<<16)|(v>>16)))
                row=dict(run=run,rom_sha256=rh,maps_member=mp,maps_sha256=mh,map_line=x['line'],store_line=y['line'],map_tick=t,store_tick=u,trace_member=tp,trace_sha256=th,pre_line=pre['line'],pre_tick=int(pre['cycles']),post_line=post['line'],post_tick=int(post['cycles']),axis_raw=x['axis_c9'],lut_raw=q,target_raw=target,pre_u32=s,post_u32=v,candidate_gain=218,candidate_count=n,alternate_gain100_counts='|'.join(map(str,alt)),classification='MODEL_CONSISTENT_NOT_DIRECT_OPERANDS')
                evidence.append(row)
                for r in tr[l:h]:
                    w=state(r);typ='ENDPOINT_VALUE_WITHIN_WINDOW' if w in (s,v) else 'INTERMEDIATE_VALUE'
                    if typ=='INTERMEDIATE_VALUE':
                        assert int(r['4528'])==s>>16 and int(r['4526'])==v&65535
                        stats['mixed']+=1
                        typ='MIXED_OLD_HIGH_NEW_LOW'
                    inside.append(dict(run=run,rom_sha256=rh,trace_member=tp,trace_sha256=th,trace_line=r['line'],sample_tick=r['cycles'],observer_pc=r['pc_hex'],map_line=x['line'],map_tick=t,store_line=y['line'],store_tick=u,old_u32=s,sample_u32=w,new_u32=v,old_high=s>>16,sample_high=int(r['4528']),new_high=v>>16,old_low=s&65535,sample_low=int(r['4526']),new_low=v&65535,classification=typ))
                    stats['inside_window']+=1
            report['runs'][run]=dict(stats)
    mixed=[r for r in inside if r['classification']=='MIXED_OLD_HIGH_NEW_LOW']
    report['mixed_unique_numeric_signatures']=len({(r['rom_sha256'],r['sample_tick'],r['old_u32'],r['sample_u32'],r['new_u32']) for r in mixed})
    report['total_calls']=len(evidence);report['total_window_samples']=len(inside);report['total_mixed']=len(mixed)
    assert len(evidence)==2311 and len(mixed)==4 and report['mixed_unique_numeric_signatures']==2
    assert sum(x['wrong_n_accepted'] for x in report['runs'].values())==0
    report['negative_checks']={'gain100_rejected_nonzero':sum(r['calls']-r['gain100_matches'] for r in report['runs'].values()),'other_count_0_1_2_rejected':2*len(evidence),'swapped_words_rejected':sum(r['calls']-r['swapped_word_matches'] for r in report['runs'].values()),'mixed_state_rejected_as_endpoint':len(mixed)}
    write_csv(out/'filter_endpoint_consistency.csv',evidence);write_csv(out/'inside_update_window.csv',inside)
    (out/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps(report,indent=2))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('warm');a.add_argument('prior');a.add_argument('out',type=pathlib.Path);args=a.parse_args()
    z=pin(args.warm,ZIP_SHA);p=pin(args.prior,PRIOR_SHA);args.out.mkdir(parents=True,exist_ok=False);audit(z,p,args.out)
