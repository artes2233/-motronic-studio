"""Single local actor, fixed B25/F20A/F22C staged experiment. No physical API."""
import hashlib,json,os,re,resource,select,subprocess,tempfile,time,uuid
from pathlib import Path

PROFILE='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
MASK='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
WORKER='71b9166d55e4fe30f870a0873dd284c7de63e57e9147bb197aca42e91e3b9dd9'
TAPE='aca734a2da6c0c5f12b56b9bf787ec0dc6c7c0c116a029734afc8ea21225cde2'
GUARD='32fe6322fa9334ad9fe117cab1f721e75191071da6f940bd2184fd3ff50b0db3'
HEADER_CPU=0xF20A
BODY_CPU=0xF21B
BUNDLE=Path(__file__).resolve().parent/'editor_vm'
PREFIX='/api/f20a-edit/'
ROUTES=('info','read','stage','apply','restore','loss','status','receipt')
PHASES={
 'BASE_NATIVE':set('event call cd cb q8 raw4663 raw44cc rawR8C q_tick form_tick r8c_tick native_reads'.split()),
 'APPLIED_NATIVE':set('event call cd cb q8 raw4663 raw44cc rawR8C q_tick form_tick r8c_tick native_reads'.split()),
 'RESTORED_NATIVE':set('event call cd cb q8 raw4663 raw44cc rawR8C q_tick form_tick r8c_tick native_reads'.split()),
 'READY':set('event tick profile_cell_raw native_paused'.split()),
 'APPLIED_VIEW_READBACK':set('event tick effective_raw underlying_rom_raw'.split()),
 'RESTORE_VIEW_READBACK':set('event tick effective_raw underlying_rom_raw why'.split()),
 'NOT_APPLIED':set('event tick why'.split()),
 'COMPLETE':set('event success applied rollback_reason input_count tick underlying_rom_immutable native_rom_check model_resets watchdog'.split()),
}
CELL={'map':'F20A','cell':'F22C','row0':2,'col0':3,'rom_sha256':PROFILE,'mask_sha256':MASK}
DRAFT={'original_raw':85,'candidate_raw':86}
def sha(b):return hashlib.sha256(b).hexdigest()
def need(x,msg):
    if not x:raise ValueError(msg)
def exact(p,n,h):
    b=p.read_bytes()
    need(len(b)==n and sha(b)==h,'Пин образа '+p.name+' не совпал.')
    return b
def exact_asset(name,cap,h):
    p=BUNDLE/name
    with p.open('rb') as f:b=f.read(cap+1)
    need(0<len(b)<=cap and sha(b)==h,'Локальный обработчик не прошёл проверку.')
    return p
def asset_pins():
    exact_asset('studio_one_actor',2*1024*1024,WORKER)
    exact_asset('input_tape.csv',65536,TAPE)
    exact_asset('guard_offline.py',32768,GUARD)
def set_worker_caps():
    for k,v in [(resource.RLIMIT_CPU,14),(resource.RLIMIT_AS,768*1024*1024),
                (resource.RLIMIT_CORE,0),(resource.RLIMIT_FSIZE,16*1024*1024)]:
        resource.setrlimit(k,(v,v))
def strict_keys(d,keys):
    need(type(d) is dict and set(d.keys())==set(keys),'Запрос не относится к выбранной операции.')
def named(d):
    strict_keys(d,CELL)
    need(d==CELL and type(d['row0']) is int and type(d['col0']) is int,'Карта/ячейка не допущена. Доступна только F20A/F22C.')
def serialize(x):return (json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n').encode()
def check_point(e,expected):
    call,raw,q,store,consumer=expected
    need((e['call'],e['cd'],e['cb'],e['q8'],e['raw4663'],e['raw44cc'])==(call,45,35,q,store,consumer),'Не совпали фактические данные карты.')
    rr=e['native_reads']
    need(isinstance(rr,list) and len(rr)==2 and all(type(r) is dict and set(r)=={'tick','pc','raw'} for r in rr),'Нет двух чтений гостя.')
    need([r['pc'] for r in rr]==[0x3703,0x3722] and [r['raw'] for r in rr]==[raw,raw]
         and 0<rr[0]['tick']<rr[1]['tick']<e['q_tick']<e['form_tick'],'Неверный источник или модельный такт чтения.')
    if call in (31,33):need(e['rawR8C']==consumer and e['r8c_tick']>e['form_tick'],'Не подтверждено использование результата.')
    else:need(e['rawR8C'] is None and e['r8c_tick']==0,'Неподтверждённый возврат рабочего состояния.')
class Actor:
    def __init__(self,edit):
        self.edit=edit;self.run_id=uuid.uuid4().hex
        self.phase='READING';self.events=[];self.pending=b'';self.offset=0
        self.native_dir=Path(tempfile.mkdtemp(prefix='edit-'+self.run_id[:8]+'-',dir=edit.base));self.log=self.native_dir/'stderr.txt'
        self.exit=None;self.p=None
    def start(self):
        self.edit.verify()
        stage=self.native_dir
        for required in ('B25_STOCK.bin','mask.bin'):
            rp=stage/required;rp.write_bytes(self.edit.rom if required.startswith('B25') else self.edit.mask);rp.chmod(0o400)
        cmd=['/usr/bin/bwrap','--new-session','--unshare-pid','--unshare-ipc','--unshare-uts',
             '--ro-bind','/usr','/usr','--ro-bind','/lib','/lib','--ro-bind','/lib64','/lib64',
             '--symlink','usr/bin','/bin','--tmpfs','/tmp','--proc','/proc','--dev','/dev',
             '--ro-bind',str(BUNDLE),'/case','--bind',str(stage),'/journal','--chdir','/case','--clearenv',
             '/usr/bin/python3','/case/guard_offline.py','/case/studio_one_actor','STOCK']
        for name in ('B25_STOCK.bin','mask.bin'):
            idx=cmd.index('--chdir')
            cmd[idx:idx]=['--ro-bind',str(stage/name),'/case/'+name]
        with self.log.open('xb') as so:
            self.p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=so,
              close_fds=True,start_new_session=True,preexec_fn=set_worker_caps)
        self.drain('READY',8)
        need(len(self.events)==2 and self.events[0]['event']=='BASE_NATIVE','Неверный порядок подготовки.')
        check_point(self.events[0],(31,85,22456,87,515))
        self.phase='READY'
    def read_event(self,until):
        while b'\n' not in self.pending:
            wait=until-time.monotonic()
            if wait<=0 or not select.select([self.p.stdout],[],[],wait)[0]:raise TimeoutError('Локальная VM не подтвердила этап.')
            chunk=os.read(self.p.stdout.fileno(),4096)
            if not chunk:raise RuntimeError('Исход VM не подтверждён.')
            self.pending+=chunk
            need(len(self.pending)<=12*1024,'Неверный объём ответа VM.')
        line,self.pending=self.pending.split(b'\n',1)
        record=json.loads(line)
        need(isinstance(record,dict) and record.get('event') in PHASES and set(record)==PHASES[record['event']],'Неизвестная запись VM.')
        self.events.append(record)
        need(len(self.events)<=10,'Слишком много событий для одной правки.')
        with (self.native_dir/'one_cell_journal.jsonl').open('ab') as f:f.write(line+b'\n')
        return record
    def drain(self,target,seconds):
        until=time.monotonic()+seconds
        while True:
            x=self.read_event(until)
            if x['event']==target:return x
    def release_control(self):
        if self.p is not None and self.p.stdin is not None and not self.p.stdin.closed:self.p.stdin.close()
    def stage(self):
        need(self.phase=='READY' and self.p.poll() is None,'Нет доступной контрольной точки.')
        self.phase='STAGED'
    def apply(self):
        need(self.phase=='STAGED' and self.p.poll() is None,'Сначала подтвердите черновик. Активный запуск должен быть доступен.')
        self.phase='APPLYING'
        self.p.stdin.write(b'A');self.p.stdin.flush()
        self.drain('APPLIED_NATIVE',8)
        need([x['event'] for x in self.events[-2:]]==['APPLIED_VIEW_READBACK','APPLIED_NATIVE'],'Нет отдельного readback.')
        rb=self.events[-2]
        need(rb['effective_raw']==86 and rb['underlying_rom_raw']==85 and rb['tick']<self.events[-1]['q_tick'],
             'Чтение активного представления не подтверждено.')
        check_point(self.events[-1],(33,86,22688,88,519))
        self.phase='ACTIVE'
    def end(self,explicit=False):
        if self.phase in ('RESTORED','CANCELLED','UNKNOWN'):return
        if explicit:
            need(self.phase=='ACTIVE' and self.p.poll() is None,'Нет подтверждённой активной правки.')
            self.p.stdin.write(b'R');self.p.stdin.flush()
        self.release_control()
        done=self.drain('COMPLETE',8)
        self.exit=self.p.wait(timeout=3)
        need(self.exit==0 and done['success'] is True and done['native_rom_check'] is True and
             done['underlying_rom_immutable'] is True and done['model_resets']==done['watchdog']==0 and done['input_count']==3542,
             'Конец VM или проверка оригинала не подтверждены.')
        check_point(self.events[-2],(35,85,22456,87,516))
        if done['applied']:
            x=self.events[-3]
            need(x['event']=='RESTORE_VIEW_READBACK' and x['effective_raw']==x['underlying_rom_raw']==85 and
                 x['tick']<self.events[-2]['q_tick'],'Нет подтверждённого возврата ячейки.')
            self.phase='RESTORED'
        else:self.phase='CANCELLED'
        self.edit.verify()
    def unknown(self):
        self.phase='UNKNOWN'
        if self.p is None:return
        self.release_control()
        try:
            self.exit=self.p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.p.kill();self.exit=self.p.wait(timeout=2)
    def status(self):
        if self.phase in ('READY','STAGED','ACTIVE') and self.p.poll() is not None:self.end()
        return self.public()
    def public(self):
        terminal=self.phase in ('RESTORED','CANCELLED')
        out={'run_id':self.run_id,'source':'NATIVE_B25_VM_FIXED_OVERLAY','phase':self.phase,'events':self.events,
             'rom_sha256':PROFILE,'mask_sha256':MASK,'worker_sha256':WORKER,'tape_sha256':TAPE,
             'logical_cell':CELL,'native_rc':self.exit,'device_write':False,'image_modified':False}
        if terminal:
            out['native_journal_sha256']=sha((self.native_dir/'one_cell_journal.jsonl').read_bytes())
            out['native_summary_sha256']=sha((self.native_dir/'summary.txt').read_bytes())
        return out
class Editor:
    def __init__(self,base,rom_file,mask_file):
        self.base=base;self.rom_file=rom_file;self.mask_file=mask_file
        self.rom=exact(rom_file,32768,PROFILE);self.mask=exact(mask_file,8192,MASK);asset_pins();self.actor=None
        h=self.rom[HEADER_CPU-0x8000:BODY_CPU-0x8000]
        body=self.rom[BODY_CPU-0x8000:BODY_CPU-0x8000+42]
        need(len(h)==17 and h[:2]==bytes((0xcd,6)) and h[8:10]==bytes((0xcb,7)) and
             sha(body)=='856f5b696702be208252d302891d5eb43ad54d609d421f6b45871dd6b556fe9f' and body[17]==85,
             'Точное определение таблицы F20A не совпало.')
        self.table={'logical_cell':CELL,'draft':DRAFT,'axis_CD':[20,30,45,65,90,125],'axis_CB':[0,8,16,32,64,96,160],
                    'shape':[6,7],'body_sha256':sha(body),'values':list(body),'read_source':'Проверенный неизменённый B25',
                    'read_write_scope':'Одна временная ячейка виртуального представления. Не ROM/RAM реального ЭБУ.'}
    def verify(self):
        asset_pins();exact(self.rom_file,32768,PROFILE);exact(self.mask_file,8192,MASK)
    def shutdown(self):
        a=self.actor
        if not a:return
        try:
            if a.phase not in ('RESTORED','CANCELLED','UNKNOWN'):a.end()
        except (ValueError,RuntimeError,TimeoutError,OSError,subprocess.SubprocessError):a.unknown()
        if a.p is not None and a.p.stdout is not None:a.p.stdout.close()
    def request(self,route,raw,evict=None):
        if route=='info':
            strict_keys(raw,());self.verify();return self.table
        if route=='read':
            named(raw)
            if self.actor and self.actor.phase not in ('RESTORED','CANCELLED','UNKNOWN'):
                self.actor.status()
                need(self.actor.phase in ('RESTORED','CANCELLED','UNKNOWN'),'Другая временная сессия ещё активна.')
            if evict:evict()
            self.shutdown()
            self.actor=Actor(self)
            try:self.actor.start()
            except (ValueError,RuntimeError,TimeoutError,OSError,subprocess.SubprocessError):self.actor.unknown();raise
            return self.actor.public()
        keys={'run_id'}
        if route=='stage':keys=keys|set(CELL)|set(DRAFT)
        strict_keys(raw,keys)
        run=raw['run_id'];a=self.actor
        need(isinstance(run,str) and re.fullmatch('[0-9a-f]{32}',run) is not None and a and a.run_id==run,'Сеанс устарел; состояние не изменено.')
        if route=='stage':
            named({k:raw[k] for k in CELL})
            need(all(type(raw[k]) is int and raw[k]==DRAFT[k] for k in DRAFT),'Допустим только черновик RAW 85 → 86.')
            a.stage()
        elif route in ('apply','restore','loss','status'):
            # Invalid order is a refusal without touching the proven state.
            if route=='apply':need(a.phase=='STAGED','Применение без подтверждённого черновика запрещено.')
            if route=='restore':need(a.phase=='ACTIVE','Активная правка не подтверждена.')
            try:
                if route=='apply':a.apply()
                elif route=='restore':a.end(explicit=True)
                elif route=='loss':a.end()
                else:return a.status()
            except (ValueError,RuntimeError,TimeoutError,OSError,subprocess.SubprocessError):
                a.unknown();raise
        elif route=='receipt':
            need(a.phase in ('RESTORED','CANCELLED'),'Завершённой квитанции нет.')
        else:raise ValueError('Нет такой операции.')
        return a.public()
