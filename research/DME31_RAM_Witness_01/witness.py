import subprocess,sys,json,csv
from pathlib import Path
def test(name,factor):
    op=f'run(single=True,factor={factor})' if factor else 'run(long=True)'
    p=subprocess.run([sys.executable,'-c','from bench import run;import json;print(json.dumps('+op+'))'],capture_output=True,text=True,check=True)
    rows,wire,end=json.loads(p.stdout)
    reads=[l.split(';') for l in p.stderr.splitlines() if ';2c5a;' in l]
    Path(name+'.json').write_text(p.stdout)
    blocks=[i for i,x in enumerate(wire) if x[3]>3200]
    data=[]
    for n,r in enumerate(rows):
        if not r[3] in ('STATUS_MOTORDREHZAHL','STATUS_ZUENDWINKEL'):continue
        i,j=blocks[n:n+2]
        tx=bytes(x[2] for x in wire[i:j-5])
        rx=bytes(x[1] for x in wire[j-5:j+1])
        t=wire[j-6][0]+wire[j-6][3]
        hits=[x for x in reads if t<int(x[0])<wire[j-5][0]]
        assert len(hits)==2,(t,hits)
        addr=205 if r[3]=='STATUS_MOTORDREHZAHL' else 174
        assert tx==bytes([6,2*n+2,1,2,0,addr,3])
        assert [int(x[2],16) for x in hits]==[addr,addr+1]
        payload=bytes(int(x[3],16) for x in hits)
        assert rx==bytes([5,2*n+3,254])+payload+b'\x03' and payload.hex()==r[4]
        assert float(r[6])==(payload[0]*40 if addr==205 else 78-.75*payload[0])
        data.append([name,r[3],tx.hex(' '),t,hits[0][0],hits[1][0],payload.hex(),rx.hex(' '),r[1],r[6]])
    assert len(data)==(1 if factor else 40)
    if not factor:
        ref=json.load(open('evidence/run30.json'))
        assert wire==ref['wire'] and end==ref['end']
    print(name,len(data),data[0],end)
    return data
a,b,c=[test(n,f) for n,f in [('A1',1),('B',1.2),('A2',1)]]
assert Path('A1.json').read_bytes()==Path('A2.json').read_bytes() and a[0][-1]!=b[0][-1]
with open('witness.csv','w',newline='') as f:
 w=csv.writer(f,delimiter=';')
 w.writerow('run job request_hex tx_terminator_start read1_tick read2_tick data_at_pc2c5a reply_hex received_tick display'.split())
 w.writerows(a+b+c+test('long',None))
