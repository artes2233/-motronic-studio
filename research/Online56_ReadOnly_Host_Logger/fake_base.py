import csv,pathlib,unittest
from ads_link import AdsLink,BoardContract,Event,IdleWitness,P15_L,P20_K

FIX=pathlib.Path(__file__).parent/'fixtures'
class Fake:
    def __init__(self):
        self.contract=BoardContract(True,True,True,False,True)
        self.t=0;self.serial=0;self.pending=[];self.all=[];self.wakes=[]
        self.releases=[];self.rates=[];self.forced=None;self.lend_delay=0;self.active=None;self.actual_wake_delay=0
    def now(self):return self.t
    def isolate(self):
        self.serial+=1;self.t+=self.lend_delay;self.active=self.forced or str(self.serial)
        return self.active
    def wake(self,g,route,bits,period,latest_start):
        assert self.active==g
        self.t+=self.actual_wake_delay
        if self.t>latest_start:raise ValueError('hardware deadline passed before wake')
        self.wakes.append((g,route,bits,period));self.t+=1;return self.t
    def uart(self,g,rate,bits,parity,stop):
        assert self.active==g
        self.rates.append((rate,bits,parity,stop))
    def enqueue(self,g,route,b,early,late):
        assert g==self.active and route==P20_K and early<=late
        if self.t>=late:raise ValueError('hardware TX deadline passed')
        row=(len(self.all)+1,b,early,late)
        self.all.append(row);self.pending.append(row)
        return row[0]
    def release(self,g):
        self.pending.clear();self.active=None;self.releases.append(g)
def make(board,**kw):
    q=dict(wake_route=P15_L,known_rates=(10000,),ticks_per_second=3200000,
           witness_ttl=3000,first_timeout=500000,inter_timeout=210000,
           sync_timeout=20000,ack_delay=3200,key_ack_delay=3200,block_gap=80000)
    q.update(kw)
    return AdsLink(board,**q)
