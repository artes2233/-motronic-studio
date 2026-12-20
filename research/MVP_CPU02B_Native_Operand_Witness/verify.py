#!/usr/bin/env python3
"""Independent read-only verification of CPU operand witness, no VM calls."""
import argparse,bisect,csv,hashlib,json,re,zipfile,collections
from pathlib import Path
ROOT_SHA='500f7b7acfc50fabc7f4dc3598d88916b7b283607549f53f3689fd10f55dff30'
ROM_SHA='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
MASK_SHA='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
HEADER='step;fetch_tick;exec_tick;end_tick;pc;next_pc;opcode;psw_before;psw_after;r42_before;r42_after;ram44d8_before;ram44d8_after;accesses'.split(';')
FILES=('diagnostics.csv','engine_status.csv','exchange.csv','summary.txt','maps.csv','trace.csv','bus_outputs.csv','speed.csv','adc_conversions.csv')
def sha(b):return hashlib.sha256(b).hexdigest()
def need(x,msg):
    if not x: raise ValueError(msg)
def access(r):
    result=[]
    for s in r['accesses'].split(',') if r['accesses'] else []:
        m=re.fullmatch(r'([RW])([12]):([0-9a-f]{1,4}):([0-9a-f]{1,4})',s)
        need(m is not None,'access syntax'); k,w,a,v=m.groups();w=int(w);a=int(a,16);v=int(v,16)
        need(v<1<<(8*w) and (w==1 or not a&1),'access width/alignment')
        result.append((k,w,a,v))
    return result
def get(r,k,w,a):
    v=[v for kk,ww,aa,v in access(r) if (kk,ww,aa)==(k,w,a)]
    need(len(v)==1,('missing/ambiguous operand',r['pc'],k,w,a));return v[0]
def num(r,k):return int(r[k])
def find(g,pc,optional=False):
    p=[r for r in g if r['pc']==pc];need(len(p)==1 or optional and not p,('PC occurrence',pc,len(p)));return p[0] if p else None
def rows(path):
    with path.open(newline='') as f:return list(csv.DictReader(f,delimiter=';'))
def witness(path,lo,hi,rom):
    need(path.stat().st_size<=4194304,'witness limit'); b=path.read_bytes();need(b'\0' not in b,'NUL'); rr=rows(path);need(rr and list(rr[0])==HEADER,'header')
    last=0; end=0
    for r in rr:
        need(None not in r and None not in r.values(),'row width'); p=int(r['pc'],16); op=int(r['opcode'],16);tick=num(r,'exec_tick')
        need(lo<=p<=hi and rom[p-32768]==op,'scope/opcode');need(last<num(r,'step') and end<=num(r,'fetch_tick')<=tick<num(r,'end_tick'),'chronology');last=num(r,'step');end=num(r,'end_tick');access(r)
        for k in ['r42_before','r42_after','ram44d8_before','ram44d8_after']:need(0<=num(r,k)<=65535,'RAW bounds')
    return rr

def analyze(root,rom_path,outputs,dest):
    need(sha(root.read_bytes())==ROOT_SHA,'root SHA');rom=rom_path.read_bytes();need(sha(rom)==ROM_SHA,'ROM SHA')
    dest.mkdir(parents=True,exist_ok=False); all_chains=[]; all_frames=[]; report={'schema':'motronic.cpu.operand-witness/v1','archive_sha256':ROOT_SHA,'rom_sha256':ROM_SHA,'mask_sha256':MASK_SHA,'scope':'VERIFIED_VM_MODEL_ACCESS; no physical units; replay, not new input scenario','runs':{}}
    with zipfile.ZipFile(root) as z:
        need(z.testzip() is None,'archive CRC')
        for run in ('base','aba'):
            p=outputs/run; trace_sha=sha(z.read(run+'/trace.csv')); tape_sha=sha(z.read(run+'.csv'))
            for name in FILES:need((p/name).read_bytes()==z.read(run+'/'+name),('stock mismatch',run,name))
            pre=witness(p/'operand_prefix.csv',0xe290,0xe37e,rom);suf=witness(p/'operands.csv',0xe37f,0xe515,rom)
            merged=sorted(pre+suf,key=lambda r:num(r,'step'));need(len({num(r,'step') for r in merged})==len(merged),'duplicate step');need(all(num(a,'end_tick')<=num(b,'fetch_tick') for a,b in zip(merged,merged[1:])),'merged chronology')
            group=[];chains=[]; count=0;latest4490=None;first_difference=None
            for r in merged:
                for k,w,a,v in access(r):
                    if (w,a)==(2,0x4490):
                        if k=='R' and latest4490 is not None:need(v==latest4490,'4490 observed history mismatch')
                        latest4490=v
                group.append(r)
                if r['pc']!='e4d5':continue
                count+=1;g=group;group=[]
                a=find(g,'e2ed');x=get(a,'R',2,0x4490);need(get(a,'W',2,0x3a)==x,'4490 read transfer')
                v=find(g,'e379',True);b=find(g,'e380',True);m=find(g,'e384',True);sh=find(g,'e395',True)
                need(bool(v)==bool(b)==bool(m)==bool(sh),'correction path completeness')
                coeff=None;stored4490=None;pre_r42=num(a,'r42_before');correction_out=pre_r42
                if b:
                    stored4490=get(v,'W',2,0x4490);need(stored4490==get(v,'R',2,0x3a),'4490 store')
                    low=get(b,'R',2,0x3a);coeff=get(b,'W',2,0x3a);need(low==stored4490&255 and coeff==(low+128)&65535,'E380 coefficient')
                    i=get(m,'R',2,0x42);need(i==pre_r42 and get(m,'R',2,0x3a)==coeff,'E384 inputs');product=i*coeff;need(get(m,'W',2,0x40)==product&65535 and get(m,'W',2,0x42)==product>>16,'E384 product')
                    old=get(sh,'R',2,0x40)|(get(sh,'R',2,0x42)<<16);need(old==product,'E395 input');shifted=(product<<9)&0xffffffff;need(get(sh,'W',2,0x40)==shifted&65535 and get(sh,'W',2,0x42)==shifted>>16,'E395 shift');correction_out=shifted>>16
                zero=find(g,'e3ae',True);
                if zero:need(get(zero,'W',2,0x42)==0,'E3AE zero')
                mul=find(g,'e40b');r42=get(mul,'R',2,0x42);factor=get(mul,'R',2,0x44e2);need(r42==(0 if zero else correction_out),'correction to E40B');prod=r42*factor;need(get(mul,'W',2,0x38)==prod&65535 and get(mul,'W',2,0x3a)==prod>>16,'E40B product')
                sh0=find(g,'e411');shift_raw=get(sh0,'R',1,0x464e);neg=find(g,'e416');shift=get(neg,'W',1,0x3c);need(shift==(-shift_raw)&255,'shift count')
                sr=find(g,'e418');need(get(sr,'R',1,0x3c)==shift,'shift operand');scaled=prod>>(shift&31);need(get(sr,'W',2,0x38)==scaled&65535 and get(sr,'W',2,0x3a)==scaled>>16,'E418 result');cp=find(g,'e427');need(scaled<=65535 and get(cp,'R',2,0x38)==scaled and get(cp,'W',2,0x42)==scaled,'E427 transfer')
                corr=find(g,'e49f');a411a=get(corr,'R',2,0x411a);ad=find(g,'e4a7');add1=get(ad,'R',2,0x38);before=get(ad,'R',2,0x42);after=get(ad,'W',2,0x42);need(before==scaled and after==(before+add1)&65535,'E4A7 add')
                ad2=find(g,'e4bc');a455a=get(ad2,'R',2,0x455a);before2=get(ad2,'R',2,0x42);after2=get(ad2,'W',2,0x42);need(after2==(before2+a455a)&65535,'E4BC add')
                val=get(r,'W',2,0x44d8);need(get(r,'R',2,0x42)==val==num(r,'ram44d8_after')==num(r,'r42_before'),'E4D5 store')
                chain={'run':run,'source_trace_sha256':trace_sha,'scenario_sha256':tape_sha,'ordinal_within_run':count,'read4490_tick':num(a,'exec_tick'),'ram4490_read':x,'store4490_tick':num(v,'exec_tick') if v else None,'ram4490_written':stored4490,'coefficient':coeff,'r42_before_correction':pre_r42,'r42_after_correction':correction_out,'e3ae_zero_tick':num(zero,'exec_tick') if zero else None,'e40b_tick':num(mul,'exec_tick'),'e40b_r42':r42,'factor44e2':factor,'shift464e':shift_raw,'shift_count':shift&31,'scaled_raw':scaled,'411a_read':a411a,'e4a7_operand':add1,'455a_read':a455a,'store44d8_tick':num(r,'exec_tick'),'store44d8_step':num(r,'step'),'raw44d8':val}
                chains.append(chain)
            need(len(chains)==446,'store count')
            # Actual bus write records, grouped by previous native E4D5 store, then model ACK.
            bus=rows(p/'bus_outputs.csv');frames=rows(p/'exchange.csv');storeticks=[c['store44d8_tick'] for c in chains]; bt=[int(b['cycle']) for b in bus];need(bt==sorted(bt),'bus chronology'); pairs=[]
            for f in frames:
                if int(f['length'])!=5:continue
                tick=int(f['ack_cycle']); i=bisect.bisect_right(storeticks,tick)-1;need(i>=0,'no store');c=chains[i];raw=int(f['word_le_raw']);payload=bytes.fromhex(f['data_hex']);need(len(payload)==5 and int.from_bytes(payload[3:5],'little')==raw==int(f['ram44d8'])==c['raw44d8'],'frame RAW')
                relevant=bus[bisect.bisect_left(bt,c['store44d8_tick']):bisect.bisect_right(bt,tick)];lo=[b for b in relevant if b['pc'].lower() in ('e504','e509') and int(b['address'],16)==0x6040];hi=[b for b in relevant if b['pc'].lower() in ('e622','e627') and int(b['address'],16)==0x6040]
                need(len(lo)==len(hi)==2 and all(int(b['byte'])==raw&255 for b in lo) and all(int(b['byte'])==raw>>8 for b in hi),'actual low/high strobe');need(int(lo[-1]['cycle'])<int(hi[0]['cycle'])<=tick,'strobe order')
                pairs.append({'run':run,'source_trace_sha256':trace_sha,'scenario_sha256':tape_sha,'store_step':c['store44d8_step'],'store_tick':c['store44d8_tick'],'low_strobe_tick':int(lo[0]['cycle']),'high_strobe_tick':int(hi[0]['cycle']),'ack_tick':tick,'raw44d8':raw,'payload_hex':f['data_hex']})
            need(len(pairs)==445,'frame count');need(len({x['store_step'] for x in pairs})==445,'frame store duplicate')
            report['runs'][run]={'trace_sha256':trace_sha,'scenario_sha256':tape_sha,'prefix_sha256':sha((p/'operand_prefix.csv').read_bytes()),'operand_sha256':sha((p/'operands.csv').read_bytes()),'native_observations':len(merged),'stores':len(chains),'correction_path_count':sum(c['coefficient'] is not None for c in chains),'frames':len(pairs),'final':chains[-1],'last_frame':pairs[-1],'stock_files_equal':len(FILES),'first_4490_read_unknown_predecessor':True}
            all_chains.extend(chains);all_frames.extend(pairs)
    for name,rr in [('chains.csv',all_chains),('frame_links.csv',all_frames)]:
        with (dest/name).open('w',newline='') as f:w=csv.DictWriter(f,list(rr[0]));w.writeheader();w.writerows(rr)
    base=report['runs']['base']['final'];aba=report['runs']['aba']['final'];need(base['raw44d8']==5289 and aba['raw44d8']==5619 and base['e40b_r42']==4445 and aba['e40b_r42']==4722,'final values')
    report['final_delta_raw']=aba['raw44d8']-base['raw44d8'];report['cause_scope']='different 4490 correction path, then same E40B factor and shift; physical meaning unknown'
    (dest/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({r:{k:report['runs'][r][k] for k in ('native_observations','stores','correction_path_count','frames')} for r in ('base','aba')},indent=2))
    return report
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('rom',type=Path);p.add_argument('outputs',type=Path);p.add_argument('dest',type=Path);a=p.parse_args();analyze(a.root,a.rom,a.outputs,a.dest)
