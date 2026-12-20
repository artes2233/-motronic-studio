"""CPU51: read-only source-pinned observed RAM-byte provenance (not complete memory trace)."""
import csv, collections, gzip, hashlib, io, json, pathlib, sys, zipfile
PIN='e14ef9d4022d179ab0f73331ea60aa8b900fcdbf138bc4c7959f72010d0bd814'
RAM_SHA='6b3b50710b87022414242a948540c19c6281417a39d894999497c6918b811096'
GZIP_SHA='9bf079ed67556093ad3619f626bf32222f827ad964e576e3d360f5f64d579091'
IDENT=dict(run_id='MVP-ADC-ABA-observer01',rom_sha256='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',mask_sha256='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',observer_archive_sha256='1720338d44a22ca6d3a4be1c97b276396f41001020621196c1f6e24d9a955470',source_archive_sha256='500f7b7acfc50fabc7f4dc3598d88916b7b283607549f53f3689fd10f55dff30',journal_archive_sha256=PIN,source_member_sha256=RAM_SHA,time_basis='MODEL_CYCLES')
def sha(x): return hashlib.sha256(x).hexdigest()
def require(x,msg):
    if not x: raise ValueError(msg)
def parse(raw):
    c=csv.DictReader(io.StringIO(raw.decode()),delimiter=';')
    require(c.fieldnames==['seq','cycle','pc','kind','address_hex','value','aux'],'header')
    out=[]
    for line,r in enumerate(c,2):
        e=dict(seq=int(r['seq']),tick=int(r['cycle']),pc=r['pc'].upper(),kind=r['kind'],addr=int(r['address_hex'],16),raw=int(r['value']),line=line)
        require(e['kind'] in ('w','r') and e['addr'] in (0x8c,0x8d,0x457c,0x457d) and 0<=e['raw']<=255,'scope')
        require(not out or (out[-1]['seq']<e['seq'] and out[-1]['tick']<=e['tick']),'order')
        out.append(e)
    return out
def load(path):
    b=pathlib.Path(path).read_bytes(); require(sha(b)==PIN,'archive SHA')
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        require(z.testzip() is None,'CRC')
        rb=z.read('adc_ram_access.csv'); gz=z.read('native_full_export.jsonl.gz')
        require(sha(rb)==RAM_SHA and sha(gz)==GZIP_SHA,'member SHA')
    rows=parse(rb)
    # Independent full-journal comparison; source CSV is authoritative for provenance.
    other=[]; n=0
    with gzip.GzipFile(fileobj=io.BytesIO(gz)) as f:
        for line in f:
            j=json.loads(line);n+=1
            require(j['seq']==n,'journal seq')
            if j['native_kind'] not in ('r','w'):continue
            require(all(j[k]==IDENT[k] for k in ('run_id','rom_sha256','mask_sha256','observer_archive_sha256','source_archive_sha256','source_member_sha256')),'identity')
            other.append(dict(seq=j['seq'],tick=j['cycles'],pc=j['pc_hex'].upper(),kind=j['native_kind'],addr=int(j['address_hex'],16),raw=j['value_raw'],line=j['source_line']))
    require(n==146739 and rows==other,'crosscheck')
    return rows,n
def walk(rows):
    last={}; changed={}; reads=[]; writes=[]
    for e in rows:
        a=e['addr']; old=last.get(a)
        if e['kind']=='w':
            state='FIRST_OBSERVED_UNKNOWN_BEFORE' if old is None else ('SAME_RAW_WRITE' if old['raw']==e['raw'] else 'OBSERVED_RAW_CHANGE')
            if state=='OBSERVED_RAW_CHANGE':changed[a]=e
            writes.append((e,state));last[a]=e
        else:
            require(old is not None and old['raw']==e['raw'],'unexplained read seq '+str(e['seq']))
            ch=changed.get(a)
            reads.append((e,old,ch))
    return reads,writes
def backward(rows,reads):
    # Deliberately independent O(n^2) reverse search, no shared state machine.
    for read,store,change in reads:
        past=[x for x in rows if x['seq']<read['seq'] and x['addr']==read['addr'] and x['kind']=='w']
        require(past and past[-1]==store and past[-1]['raw']==read['raw'],'independent store')
        distinct=next((past[i] for i in range(len(past)-1,0,-1) if past[i]['raw']!=past[i-1]['raw']),None)
        require(distinct==change,'independent change')
def pairs(rows,reads):
    idx={e['seq']:(e,s,c) for e,s,c in reads};out=[];used=set()
    for e,s,c in reads:
        if e['seq'] in used or e['addr'] not in (0x8c,0x457c):continue
        partner=idx.get(e['seq']+1)
        if partner is None or partner[0]['addr']!=e['addr']+1:continue
        f,t,d=partner
        same=(e['tick'],e['pc'])==(f['tick'],f['pc'])
        # Same instruction/tick still does not establish physical atomicity.
        co_store=(s['seq']+1==t['seq'] and (s['tick'],s['pc'])==(t['tick'],t['pc']))
        between=[x['seq'] for x in rows if e['seq']<x['seq']<f['seq'] and x['kind']=='w' and x['addr'] in (e['addr'],f['addr'])]
        out.append(dict(low_read_seq=e['seq'],high_read_seq=f['seq'],low_pc=e['pc'],high_pc=f['pc'],low_tick=e['tick'],high_tick=f['tick'],delta_ticks=f['tick']-e['tick'],address=f'{e["addr"]:04X}',low_raw=e['raw'],high_raw=f['raw'],word_le_same_pc_tick=e['raw']+256*f['raw'] if same else '',pair_kind='SAME_PC_TICK' if same else 'SPLIT_READ_NOT_WORD',low_write_seq=s['seq'],high_write_seq=t['seq'],same_observed_write_pair=co_store,interposed_observed_write_count=len(between),atomicity='UNKNOWN'))
        used.update((e['seq'],f['seq']))
    return out,used
def emit(path,rows):
    require(bool(rows),'empty output')
    with path.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
def main(src,out):
    rows,n=load(src); reads,writes=walk(rows);backward(rows,reads); pairs_,used=pairs(rows,reads)
    b=[];g=collections.defaultdict(list)
    for r,s,c in reads:
        age=r['tick']-s['tick']; ca=None if c is None else r['tick']-c['tick']
        q=dict(**IDENT,read_seq=r['seq'],read_tick=r['tick'],read_pc=r['pc'],address=f'{r["addr"]:04X}',read_raw=r['raw'],read_source_line=r['line'],last_write_seq=s['seq'],last_write_tick=s['tick'],last_write_pc=s['pc'],last_write_raw=s['raw'],last_write_source_line=s['line'],write_age_ticks=age,last_observed_change_seq=c['seq'] if c else '',last_observed_change_tick=c['tick'] if c else '',last_observed_change_pc=c['pc'] if c else '',last_observed_change_source_line=c['line'] if c else '',change_age_ticks=ca if ca is not None else '',change_age_status='UNKNOWN_BEFORE_FIRST_WRITE' if c is None else 'OBSERVED_CHANGE_ONLY')
        b.append(q);g[(q['address'],r['pc'],s['pc'])].append(q)
    group=[]
    for (a,rp,wp),rr in sorted(g.items()):
        ages=[x['write_age_ticks'] for x in rr];ca=[x['change_age_ticks'] for x in rr if x['change_age_ticks']!='']
        group.append(dict(address=a,reader_pc=rp,last_observed_writer_pc=wp,reads=len(rr),write_age_min=min(ages),write_age_max=max(ages),change_age_known=len(ca),change_age_min=min(ca) if ca else '',change_age_max=max(ca) if ca else '',older_change_than_write=sum(x['change_age_ticks']!='' and x['change_age_ticks']>x['write_age_ticks'] for x in rr)))
    summary=dict(**IDENT,scenario_sha256=None,source_full_journal_events=n,byte_observations=len(rows),byte_reads=len(reads),byte_writes=len(writes),write_classes=dict(collections.Counter(state for _,state in writes)),reads_matched=len(reads),reads_change_age_unknown=sum(c is None for _,_,c in reads),reads_change_age_older_than_write=sum(x['change_age_ticks']!='' and x['change_age_ticks']>x['write_age_ticks'] for x in b),max_write_age_ticks=max(x['write_age_ticks'] for x in b),max_observed_change_age_ticks=max(x['change_age_ticks'] for x in b if x['change_age_ticks']!=''),read_pairs=dict(collections.Counter(p['pair_kind'] for p in pairs_)),unpaired_reads=len(reads)-len(used),split_pairs_same_observed_write_pair=sum(p['same_observed_write_pair'] for p in pairs_ if p['pair_kind']=='SPLIT_READ_NOT_WORD'),split_pair_delta_ticks=dict(collections.Counter(p['delta_ticks'] for p in pairs_ if p['pair_kind']=='SPLIT_READ_NOT_WORD')),pair_interposed_observed_writes=sum(p['interposed_observed_write_count'] for p in pairs_),independent_reverse_checks=len(reads),scope='VERIFIED_HOST_ARCHIVE; only observed writes/reads; not complete RAM, no physical timing or causal dependency')
    out.mkdir()
    emit(out/'byte_read_origins.csv',b)
    emit(out/'reader_writer_stats.csv',group)
    emit(out/'read_pair_witnesses.csv',pairs_)
    emit(out/'byte_writes.csv',[dict(**e,classification=s) for e,s in writes])
    (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2))
if __name__=='__main__': main(pathlib.Path(sys.argv[1]),pathlib.Path(sys.argv[2]))
