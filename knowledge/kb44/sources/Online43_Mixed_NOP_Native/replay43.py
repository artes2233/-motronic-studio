#!/usr/bin/env python3
"""Replay actual Online43 native mixed captured streams through evolved Online42 host FSM."""
from pathlib import Path
import csv,json,sys
root=Path(sys.argv[1])
src=Path(sys.argv[2]).read_text()
src=src[:src.index('# Native VM byte replay.')]
src=src.replace('        if self.cmd == 7 and self.arg==0:', '''        if self.cmd == 9 and self.arg==0:
            return [3,seq,9,3],None,None
        if self.cmd == 7 and self.arg==0:''')
src=src.replace('            if self.buf[2]!=self.rtype or self.buf[1]!=self.seq+1:', '''            if self.q.cmd == 9:
                if (self.buf[2],len(self.buf)-4) not in ((0x09,0),(0xfc,5)):
                    self.fail('DTC continuation shape');return
                self.rtype=self.buf[2]
            if self.buf[2]!=self.rtype or self.buf[1]!=self.seq+1:''')
src=src.replace("            else: self.samples[(7,0)]=(p,t)", """            elif self.q.cmd==9: self.samples[(9,0)]=((self.buf[2],p),t)
            else: self.samples[(7,0)]=(p,t)""")
assert "DTC continuation shape" in src
namespace={}
exec(src,namespace); Poller,Read=namespace['Poller'],namespace['Read']

def rows(p,name):
    with (p/(name+'.csv')).open() as f:return list(csv.DictReader(f,delimiter=';'))
for path in sorted(x for x in root.iterdir() if x.is_dir() and '_nop' in x.name):
    out=[]; f=object(); poller=Poller(out.append,500_000,210_000)
    obs=rows(path,'snapshot_read'); wire=rows(path,'wire')
    tx=[int(r['data'],16) for r in rows(path,'client') if r['event']=='TX']
    poller.start(int(wire[0]['sample_stop'])-1,f)
    nxt=0
    for w in wire:
        assert w['wire_result']=='OK',w
        t=int(w['sample_stop']);poller.byte(t,int(w['decoded']),f)
        assert poller.state!='fenced',(path,t,poller.why)
        if poller.state!='ready':continue
        if nxt:
            last=obs[nxt-1]; cmd=int(last['command'],16)
            p=bytes.fromhex(' '.join(x.zfill(2) for x in last['data_hex'].split()))
            if cmd==3:
                for i,v in enumerate(p): assert poller.sample(t,(3,0x457c+i),0)==(1,v,0,True)
            elif cmd==8:assert poller.sample(t,(8,0),0)==(1,int.from_bytes(p,'big'),0,True)
            elif cmd==7:assert poller.sample(t,(7,0),0)==(1,p,0,True)
            else:assert poller.sample(t,(9,0),0)==(1,(int(last['reply'],16),p),0,True)
        if nxt==len(obs):break
        cmd=int(obs[nxt]['command'],16)
        q=Read(cmd,0x457c,2) if cmd==3 else Read(cmd)
        assert poller.start_read(t,q)
        nxt+=1
    assert nxt==len(obs) and out==tx,(path,nxt,len(obs),len(out),len(tx))
    print(path.name, len(obs), 'mixed blocks;',len(tx),'TX wire bytes matched')
