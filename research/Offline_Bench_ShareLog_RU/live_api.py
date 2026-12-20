"""Local paused ADC VM session, exactly one pinned worker, no hardware."""
import csv
from hmac import compare_digest
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import select
import subprocess
import tempfile
import time

PROTOCOL='motronic405-adc-live-v1'
MUX_PROTOCOL='motronic405-vm-mux-live-v1'
MUX_ADDR={0:'463c',1:'463d'}
IDLE=300
STATE_FIELDS={'status','id','model_cycle','horizon','steps','pending','applied','sampled','superseded',
              'rpm_word_4472_raw','maf_457c_raw','effective_r8c_raw','final_44d8_raw','flags_4006_raw','adc'}
class Reject(ValueError):pass

def integer(v,lo,hi):
    return type(v) is int and lo<=v<=hi
def check(b,msg):
    if not b:raise RuntimeError(msg)

class ADCSession:
    def __init__(self,bench,config,renderer,limits,profile):
        self.config=config;self.command_log=[];self.profile=profile;self.mux=profile=='mux';self.protocol=MUX_PROTOCOL if self.mux else PROTOCOL
        self.no_aliases=renderer['no_aliases'];self.horizon=config['duration_model_cycles'];self.current=None;self.count=0
        self.ident=secrets.token_urlsafe(24);self.last=time.monotonic()
        self.tmp=tempfile.TemporaryDirectory(prefix='live-',dir=bench.private)
        self.p=self.err=None
        try:
            self.out=Path(self.tmp.name)
            tape=self.out/'initial.csv'
            scenario=renderer['render'](config)
            self.initial_scenario_sha256=hashlib.sha256(scenario.encode('ascii')).hexdigest()
            with tape.open('x',encoding='ascii') as f:f.write(scenario)
            self.err=(self.out/'worker.log').open('xb')
            args=[str(bench.root_files[k]) for k in ('mux_runner' if self.mux else 'live_runner','rom','mask')]
            self.p=subprocess.Popen(args+[str(tape),str(self.out),str(self.horizon)],cwd=self.out,
                    stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.err,env={'LANG':'C','LC_ALL':'C'},
                    close_fds=True,preexec_fn=limits,bufsize=0)
            hello=self.read()
            check(set(hello)=={'status','protocol','model_cycle','horizon'} and
                  hello['status']=='READY' and hello['protocol']==self.protocol and
                  integer(hello['model_cycle'],0,0) and type(hello['horizon']) is int and
                  hello['horizon']==self.horizon,'worker handshake rejected')
            self.send('STATUS')
        except BaseException:
            self.close();raise
    def close(self):
        if self.p is not None:
            if self.p.poll() is None:
                self.p.terminate()
                try:self.p.wait(timeout=.5)
                except subprocess.TimeoutExpired:self.p.kill();self.p.wait(timeout=.5)
            self.p.stdin.close();self.p.stdout.close()
        if self.err is not None:self.err.close()
        self.tmp.cleanup()
    def read(self):
        until=time.monotonic()+12;buf=b''
        while not buf.endswith(b'\n'):
            left=until-time.monotonic()
            if left<=0 or len(buf)>=4096 or not select.select([self.p.stdout],[],[],left)[0]:
                raise RuntimeError('worker reply timed out or oversized')
            x=os.read(self.p.stdout.fileno(),4096-len(buf))
            check(bool(x),'worker pipe closed')
            buf+=x
            check(b'\n' not in buf[:-1],'unsolicited worker data')
        check(time.monotonic()<until,'late worker reply')
        r=json.loads(buf.decode('ascii'),object_pairs_hook=self.no_aliases)
        check(type(r) is dict,'bad worker receipt')
        return r
    def validate_receipt(self,r,op,n,args):
        fields=STATE_FIELDS|({'mux_model','mux','xram_raw'} if self.mux else set())
        check(set(r)==fields and integer(r.get('id'),n,n) and integer(r.get('horizon'),self.horizon,self.horizon)
            and integer(r.get('model_cycle'),0,self.horizon+128) and integer(r.get('steps'),0,14000000)
            and integer(r.get('pending'),0,16) and all(integer(r.get(k),0,64) for k in ('applied','sampled','superseded'))
            and r['sampled']+r['superseded']<=r['applied'] and r['pending']+r['applied']<=64,'invalid worker state')
        statuses={'STATUS':{'STATUS'},'RUN':{'REACHED'},'STEP':{'QUEUED','SLOT_CONFLICT','QUEUE_CAP'},'MUXSTEP':{'QUEUED','SLOT_CONFLICT','QUEUE_CAP'},'FINISH':{'SEALED_STOCK'}}
        check(type(r['status']) is str and r['status'] in statuses[op],'unexpected worker outcome')
        check(all(integer(r.get(k),0,65535) for k in ('rpm_word_4472_raw','maf_457c_raw','effective_r8c_raw','final_44d8_raw'))
              and integer(r.get('flags_4006_raw'),0,255),'invalid worker raw quantities')
        a=r['adc'];check(type(a) is list and len(a)==8,'invalid ADC vector')
        for ch,d in enumerate(a):
            check(type(d) is dict and set(d)=={'channel','external_raw10','sample_raw10','sample_cycle'}
                  and integer(d['channel'],ch,ch) and integer(d['external_raw10'],0,1023),'invalid ADC input receipt')
            vr,ct=d['sample_raw10'],d['sample_cycle']
            check((vr is None and ct is None) or (integer(vr,0,1023) and integer(ct,0,r['model_cycle'])),
                  'invalid ADC sample witness')
        if self.mux:
            check(r['mux_model'] is True and type(r['mux']) is list and len(r['mux'])==8,'invalid MUX vector')
            for i,d in enumerate(r['mux']):
                check(type(d) is dict and set(d)=={'slot','external_raw10','sample_raw10','sample_cycle'}
                      and integer(d['slot'],i,i) and integer(d['external_raw10'],0,1023),'invalid MUX code')
                raw,t=d['sample_raw10'],d['sample_cycle']
                check((raw is None and t is None) or (integer(raw,0,1023) and integer(t,0,r['model_cycle'])),
                      'invalid MUX sampled code')
            check(type(r['xram_raw']) is dict and set(r['xram_raw'])=={'463C','463D','463F','4644'}
                  and all(integer(x,0,255) for x in r['xram_raw'].values()),'invalid published state')
        if self.current:
            prev=self.current
            for k in ('model_cycle','steps','applied','sampled','superseded'):
                check(r[k]>=prev[k],'backward worker sequence')
            if op=='RUN':
                check(args[0]<=r['model_cycle']<=args[0]+128 and r['steps']>prev['steps'] and
                      r['pending']+r['applied']==prev['pending']+prev['applied'],'RUN did not reach requested boundary')
            else:
                change=int(op in ('STEP','MUXSTEP') and r['status']=='QUEUED')
                check(all(r[k]==prev[k] for k in ('model_cycle','steps','applied','sampled','superseded','adc')+('mux','xram_raw')*int(self.mux))
                      and r['pending']==prev['pending']+change,'mutation on a paused command')
        else:check(r['model_cycle']==0 and r['steps']==0 and r['pending']==0,'initial state not paused')
    def send(self,op,*args):
        self.count+=1
        line=' '.join(map(str,(op,self.count,*args)))+'\n'
        self.p.stdin.write(line.encode('ascii'))
        r=self.read();self.validate_receipt(r,op,self.count,args)
        self.current=r;self.last=time.monotonic()
        commands={'STATUS':(),'RUN':('target',),'STEP':('target','channel','raw10'),
                  'MUXSTEP':('target','channel','raw10'),'FINISH':()}
        self.command_log.append(dict(id=self.count,op=op,args=dict(zip(commands[op],args)),
                                     result=r['status'],actual_model_tick=r['model_cycle']))
        return r
    def report(self,status='paused'):
        return {'status':status,'mode':'offline_stock_B25_VM_paused','profile':self.profile,'session':self.ident,'state':self.current}
    def seal(self,read_data,file_max):
        self.send('FINISH')
        check(self.p.wait(timeout=2)==0,'worker did not exit cleanly')
        summary=read_data(self.out/'summary.txt',8192).strip()
        checks=('status=complete','resets=0','watchdog=0','HSI_lost=0','HSO_overwrite=0','overruns=0','collisions=0',
                'ROM_check=PASS','offline_no_uart_client=1')
        check(all(k in summary.split() for k in checks),'sealed summary failed')
        trace=read_data(self.out/'trace.csv',file_max)
        audit=read_data(self.out/'adc_requests.csv',65536)
        rows=list(csv.DictReader(io.StringIO(audit),delimiter=';'))
        check(sum(x['event']=='FIRST_ADC_SAMPLE' for x in rows)==self.current['sampled'],'audit count disagrees')
        out={**self.report('sealed'),'trace_csv':trace,'audit_csv':audit,'summary':summary,
             'run_config':self.config,'initial_scenario_sha256':self.initial_scenario_sha256,'manual_commands':self.command_log}
        if self.mux:
            pub=read_data(self.out/'mux_publications.csv',2*1024*1024)
            out.update(mux_publications_csv=pub,mux_witness=publication_witness(rows,pub))
        return out
def publication_witness(audit,pub_csv):
    # For a requested slot, report only matching observed events, not a
    # temperature conversion. Stop attribution at next apply on this slot.
    pub=list(csv.DictReader(io.StringIO(pub_csv),delimiter=';'))
    result=[]
    applied=[a for a in audit if a['event']=='APPLIED']
    sampled={a['id']:a for a in audit if a['event']=='FIRST_ADC_SAMPLE'}
    for x in applied:
        slot=int(x['channel'])-8
        check(slot in MUX_ADDR,'unexpected applied MUX channel')
        t=int(x['actual_cycle']);v=int(x['requested_raw'])
        s=sampled.get(x['id'])
        match=None
        if s:
            ts=int(s['actual_cycle'])
            after=min([int(y['actual_cycle']) for y in applied if y['channel']==x['channel']
                       and int(y['id'])!=int(x['id']) and int(y['actual_cycle'])>=t],default=10**12)
            match=next((p for p in pub if p['selector']==str(slot) and p['address'].lower()==MUX_ADDR[slot]
                and ts<=int(p['cycle'])<after and int(p['stored_raw8'])==v>>2
                and p['stored_raw8']==p['packed_hi']),None)
        result.append(dict(slot=slot,request_id=int(x['id']),requested_raw10=v,target_cycle=int(x['target_cycle']),
            applied_cycle=t,first_sample_cycle=None if s is None else int(s['actual_cycle']),
            first_sample_raw10=None if s is None else int(s['observed_raw']),
            matching_publication_cycle=None if match is None else int(match['cycle']),
            matching_publication_raw8=None if match is None else int(match['stored_raw8']),
            publication_address=MUX_ADDR[slot].upper()))
    return result

class ADCManager:
    def __init__(self,bench,renderer,limits,read_data,file_max):
        self.bench=bench;self.renderer=renderer;self.limits=limits
        self.read_data=read_data;self.file_max=file_max;self.active=None
    def close(self):
        old,self.active=self.active,None
        if old:old.close()
    def expire(self):
        if self.active and time.monotonic()-self.active.last>=IDLE:self.close()
    def start(self,obj,profile='adc'):
        self.expire()
        if self.active:raise Reject('Уже есть сеанс; завершите или сбросьте его.')
        c=self.renderer['validate'](obj)
        if c['steps']:raise Reject('Начните без ступеней ADC; ставьте их после запуска сеанса.')
        self.active=ADCSession(self.bench,c,self.renderer,self.limits,profile)
        return self.active.report()
    def command(self,obj):
        self.expire();a=self.active
        if not a:raise Reject('Нет живого сеанса; начните новый.')
        if type(obj) is not dict:raise Reject('Неверная команда.')
        ident=obj.get('session');op=obj.get('op')
        if not isinstance(ident,str) or not ident.isascii() or not compare_digest(ident,a.ident):
            raise Reject('Не совпал ID сеанса; операция не выполнялась.')
        if type(op) is not str or op not in ('RUN','STEP','MUXSTEP','STATUS','FINISH','CANCEL'):
            raise Reject('Неверная команда.')
        if (op=='STEP' and a.mux) or (op=='MUXSTEP' and not a.mux):
            raise Reject('Эта команда не относится к выбранному профилю.')
        fields={'RUN':{'target'},'STEP':{'target','channel','raw10'},'MUXSTEP':{'target','channel','raw10'}}.get(op,set())
        if set(obj)!={'session','op'}|fields:raise Reject('Неверные поля команды.')
        cur=a.current['model_cycle']
        if op in ('RUN','STEP','MUXSTEP') and not integer(obj['target'],cur+1,a.horizon-int(op!='RUN')):
            raise Reject('Цель должна быть в будущем, в пределах выбранного горизонта.')
        if op in ('STEP','MUXSTEP') and not (integer(obj['channel'],0,1 if a.mux else 7) and integer(obj['raw10'],0,1023)):
            raise Reject('Неверный канал профиля или RAW10 вне 0–1023.')
        if op=='FINISH' and (cur<a.horizon or a.current['pending']):
            raise Reject('Доведите VM до конца горизонта перед завершением.')
        if op=='CANCEL':
            self.close();return {'status':'cancelled','mode':'offline_stock_B25_VM_paused'}
        if a.count>=250 and op!='FINISH':raise Reject('Лимит команд; завершите или сбросьте сеанс.')
        try:
            if op=='FINISH':
                r=a.seal(self.read_data,self.file_max)
                self.close();return r
            args=(obj['target'],obj['channel'],obj['raw10']) if op in ('STEP','MUXSTEP') else (obj['target'],) if op=='RUN' else ()
            a.send(op,*args)
            return a.report()
        except BaseException:
            self.close();raise
