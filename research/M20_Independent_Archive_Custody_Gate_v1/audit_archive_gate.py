"""Focused, non-VM verification of one exact M20 archive-gate build, plus denied synthetic mutations."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import argparse,csv,io,json,re,socket,subprocess,sys,zipfile
from pathlib import Path
from types import ModuleType

P='actual/failure_raw/'
M18='e53640c3d28f8d9b67c2934b9bb9d90f0bd226fe033e20094c17fad68ad79459'
A20='b016fce27929d5786673d9fe44c4f8b62a4396ed56be1374e0d42f180b601b37'
R20='8a338b30f871df65cdaee8c6a496381ffc4a923e093766c125242df3a393a5e0'
R18='5de391fb97e5b545341509699191633f481362213506efae3b1596495c9d59f3'
H=lambda b:sha256(b).hexdigest()
G=lambda x:json.dumps(x,separators=(',',':'),allow_nan=False).encode()
need=lambda x,m:None if x else (_ for _ in ()).throw(ValueError(m))
def nr(r,*ks):return tuple(int(r[k]) for k in ks)

def pinned(p,h):
    b=p.read_bytes();need(H(b)==h,'PIN '+p.name);return b
def unseal(b):
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        nn=z.namelist();need(len(nn)==len(set(nn)) and z.testzip() is None,'ZIP_CRC')
        return {n:z.read(n) for n in nn}
def item(f,suffix):
    ns=[n for n in f if n==suffix or n.endswith('/'+suffix)]
    need(len(ns)==1,'ROLE '+suffix);return f[ns[0]]
def cols(b):
    return list(csv.DictReader(io.StringIO(b.decode('ascii')),delimiter=';'))
def writecols(r0, mut, row):
    rd=cols(r0); header=';'.join(rd[0])
    rd[row-2].update(mut)
    return (header+'\n'+''.join(';'.join(r.values())+'\n' for r in rd)).encode('ascii')
def forbid(*a,**kw):raise AssertionError('No subprocess or socket allowed')
def import_exact(f,n):
    data=item(f,n+'.py'); m=ModuleType(n);sys.modules[n]=m
    exec(compile(data,n+'.py','exec'),m.__dict__)
    return m,H(data)

def audit(a):
    candidate=unseal(pinned(a.candidate,a.candidate_sha256))
    old=unseal(pinned(a.m18,M18)); f20=unseal(pinned(a.architect,A20))
    r20=item(f20,'witness_report.json');need(H(r20)==R20,'ARCHITECT_REPORT_ROLE')
    r=json.loads(r20);n18=pinned(a.independent_m18,R18);n=json.loads(n18)
    need(item(candidate,'witness_report.json')==r20 and item(candidate,'independent_actual_negative.json')==n18,'EMBEDDED_EXACT_AUTHORITY')
    sm=dict(l.split('  ',1)[::-1] for l in item(candidate,'SHA256SUMS.txt').decode('ascii').splitlines())
    need(len(candidate)==8 and len(sm)==7 and set(sm)==set(candidate)-{'SHA256SUMS.txt'} and all(H(candidate[k])==v for k,v in sm.items()),'FINAL_LEDGER')
    subprocess.Popen=socket.socket=forbid
    C,ch=import_exact(candidate,'archive_custody'); V,vh=import_exact(candidate,'verify_m20_archive')
    need(ch=='b9781b0ca6d5a932691fd2b5d06cbd19d31a8da26f69e02862bc46b59f2ef717' and
         vh=='4fd44c4ce9d99fd807f249f3f352cb19707c6f8fef7763f0d1795d2d936733f1' and
         H(item(candidate,'archival_result.json'))=='88e56d2b1b80a78750bd307e2e67f6297080f4e64580ce6cc32fef92cb2e04dd','DECLARE_EXACT_FROZEN_CODE_AND_RESULT')
    vals,rows,cross=V.collect(old,r,n)
    need(cross['A_group']==6 and cross['A_group_first_last_ordinals']==[703,818] and cross['inert_B_applied'] is False,'CANDIDATE_CROSS_STAGE_REPORT')
    fence,pair,edges,read=vals[-1]
    need(fence.current_group==6,'FOCUS_CASE')
    ok=C._check_archive_shape(fence,pair,edges,read)
    need(ok['old_tokens']==[347,348] and ok['native_pop_ticks']==[1568714,1568764] and
         ok['allows_live_switch'] is ok['native_B_qualified'] is ok['mixed_sector_qualified'] is ok['pending_bits_observed_here'] is False,
         'NO_PROMOTION_FROM_A_OBSERVATION')
    gc=cols(old[P+'group_commits.csv'])
    s1,=cols(old[P+'rpm_stages.csv'])
    rb=cols(old[P+'resumes.csv'])[-1]
    need(nr(gc[6],'group','commit_cycle','first_ordinal','last_ordinal')==(6,1552000,703,818) and
         nr(s1,'stage_cycle','preserved_events')==(1553022,818) and s1['prefix_fingerprint']==gc[6]['prefix_fingerprint']=='80ad28949e567fb1' and
         nr(rb,'paused_step','first_step','paused_cycle','post_cycle')==(117521,117522,1553022,1553078) and
         all(x.group==6 and x.pin=='HSI1' and x.ordinal<=818 for x in edges),
         'CLOCK_STAGE_ALREADY_COMMITTED_CONTINUITY')
    ds={}
    def refuse(label,action,reason):
        try:action()
        except ValueError as ex:
            need(str(ex)==reason,'WRONG_DENIAL '+label+' '+str(ex));ds[label]=str(ex)
        else:need(False,'UNEXPECTED_ACCEPT '+label)
    shape=C._check_archive_shape
    for label,z,k,message in [
      ('old_pair_reorder',(pair[1],pair[0]),read,'CUSTODY_TOKEN_ROLE'),
      ('old_capture_and_pop_both_removed',pair[:1],read[:1],'CUSTODY_EXACT_ROLES'),
      ('old_duplicate_even_if_dest_same_raw',pair,(read[0],replace(read[1],token=read[0].token)),'CUSTODY_NATIVE_POP_AUTHORITY'),
      ('foreign_ring_token_same_raw_and_destination',pair,(read[0],replace(read[1],ring_token=347)),'CUSTODY_RING_TOKEN'),
      ('same_raw_due_is_not_native_read',pair,(replace(read[0],kind='HSI_DUE_ELAPSED_WITH_PENDING'),read[1]),'CUSTODY_NATIVE_POP_AUTHORITY')]:
        refuse(label,lambda z=z,k=k:shape(fence,z,edges,k),message)
    refuse('pending_bit_label_not_actual_clearance',lambda:shape(replace(fence,irq_evidence='ASSUMED_SERVED_FROM_HSI_DUE'),pair,edges,read),'CUSTODY_SCOPE_MUST_STAY_ARCHIVED')
    refuse('new_B_preset_not_allowed_after_A_qualification',lambda:shape(replace(fence,next_half=1600),pair,edges,read),'CUSTODY_NEVER_AUTHORIZE_NEW_RATE')
    refuse('move_same_old_tokens_to_aborted_g7',lambda:shape(replace(fence,current_group=7,previous_group=6,origin=1800000),pair,edges,read),'CUSTODY_PRIOR_OBSERVED_GROUPS_ONLY')
    # Synthetic unit tests intentionally call internal collector without its external-byte checks, to test separate guards.
    def altered_json(name,alter,failmsg):
        changed=dict(old);o=json.loads(changed[name]);alter(o);changed[name]=G(o)
        refuse(alter.__name__,lambda:V.collect(changed,r,n),failmsg)
    def same_PID_foreign_birth(ext):ext['snapshots'][2]['process']['kernel_start_ticks']+=1
    altered_json('actual/external_proc.json',same_PID_foreign_birth,'M20_SOURCE_PIDFD_PROCESS_BIRTH')
    def entire_stage_ACK_same_numbers_foreign_epoch(log):
        log[7]['response']['run_id']='liverpmrun-'+'0'*32
        log[7]['response']['launcher_nonce']='1'*48
    altered_json('actual/actual_http_transcript.json',entire_stage_ACK_same_numbers_foreign_epoch,'M20_ORIGINAL_ACK_AND_PROC_WITNESS')
    def frozen_prefix_wrong_stage_nonce(log):log[7]['request']['pause_nonce']='0'*32
    altered_json('actual/actual_http_transcript.json',frozen_prefix_wrong_stage_nonce,'M20_PRIOR_REVISION_AND_PAUSE_NONCE')
    def failed_resume_wrong_epoch(log):log[-1]['request']['pause_nonce']='0'*32
    altered_json('actual/actual_http_transcript.json',failed_resume_wrong_epoch,'M20_REFUSED_RESUME_FROM_ACTUAL_STAGED_EPOCH')
    def frontier_edited_after_stage(log):log[7]['response']['state']['scheduled_events']+=1
    altered_json('actual/actual_http_transcript.json',frontier_edited_after_stage,'M20_SOURCE_COMMITTED_PREFIX_UNCHANGED')
    def source_blob(changes,role,line,expected):
        changed=dict(old); rec=deepcopy(n)
        changed[P+role]=writecols(changed[P+role],changes,line)
        # Model a hostile inner fixture that recomputes a self-reported role hash. No public pin is replaced.
        rec['source_hashes'][role]=H(changed[P+role])
        return changed,rec
    rob=rows[-1][0]
    f,rehashed=source_blob({'aux':'6'},'native_sensor.csv',rob['read_line'],n)
    refuse('relabeled_actual_read_with_wrong_register_after_local_rehash',lambda:V.collect(f,r,rehashed),'M20_SOURCE_NATIVE_RING_JOIN')
    f,rehashed=source_blob({'pop_seq':str(read[1].native_seq)},'native_opcodes.csv',rob['opcode_line'],n)
    refuse('same_ring_raw_wrong_actual_pop_sequence_after_local_rehash',lambda:V.collect(f,r,rehashed),'M20_SOURCE_NATIVE_RING_JOIN')
    class FakeBytes:
        def __init__(self,b):self.b=b
        def open(self,*a):return io.BytesIO(self.b)
    cp=a.m18.read_bytes()
    raw_ref=a.independent_m18.read_bytes()
    transplant=raw_ref
    for key,fill in [('job_id','b'),('run_id','c'),('launcher_nonce','d')]:
        original=n['ids'][key]
        if key=='launcher_nonce':forged=fill*48
        else:forged=original[:-32]+fill*32
        transplant=transplant.replace(original.encode(),forged.encode())
    need(len(transplant)==len(raw_ref)==5400 and transplant!=raw_ref,'SAME_LENGTH_TRANSPLANT_FIXTURE')
    refuse('entire_provenance_transplant_exact_size_same_values',lambda:V.grab(FakeBytes(transplant),5400,R18),'M20_EXTERNAL_AUTHORITY')
    for label,raw0,h,size in [('untrusted_outer_checkpoint_same_length',cp[:-1]+bytes([cp[-1]^1]),M18,len(cp)),
          ('coherently_rehashed_self_report_not_external_authority',G(rehashed),R18,5400)]:
        refuse(label,lambda raw0=raw0,h=h,size=size:V.grab(FakeBytes(raw0),size,h),'M20_EXTERNAL_AUTHORITY')
    e=replace(fence.epoch,source_sha256='a'*64,job_id='liverpmjob-'+'b'*32,run_id='liverpmrun-'+'c'*32,launcher_nonce='d'*48)
    p2=tuple(replace(x,input=replace(x.input,epoch=e)) for x in pair)
    e2=tuple(replace(x,epoch=e) for x in edges);r2=tuple(replace(x,epoch=e) for x in read)
    shifted=shape(replace(fence,epoch=e),p2,e2,r2)  # Names alone never prove provenance.
    need(shifted['allows_live_switch'] is False and shifted['native_B_qualified'] is False,'PRIVATE_SHAPE_CANNOT_ENABLE_B')
    return dict(status='PASS_EXACT_ARCHIVE_CUSTODY_ONLY',candidate_sha256=a.candidate_sha256,gate_sha256=ch,entry_sha256=vh,
                authoritative_case_g6=ok,raw_original_member_joins=rows[-1],
                protected_frontier=dict(previously_committed_group=6,first=703,last=818,t=1552000,fingerprint='80ad28949e567fb1'),
                linux_worker_resumed_same_virtual_instruction_timeline=True,old_token_native_rings=[{'pc':'dfcf','register':x.hsi_register,
                 'token':x.token,'raw_t1':x.raw_t1,'ring_address':x.ring_address} for x in read],
                focus_denials=ds,private_shape_not_authority_even_if_all_epoch_labels_transplanted=True,
                IRQ_served_at_origin='UNOBSERVED_NOT_DUE_OR_PIN_LEVEL',can_admit_B=False,VM_or_hardware_sessions=0,
                M18_refusal_bytes_unchanged=H(cp)==M18)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('candidate','m18','architect','independent_m18'):p.add_argument(n,type=Path)
    p.add_argument('--candidate-sha256',required=True)
    a=p.parse_args();need(re.fullmatch('[a-f0-9]{64}',a.candidate_sha256),'EXACT_CANDIDATE_SHA')
    print(json.dumps(audit(a),indent=2,sort_keys=True))
