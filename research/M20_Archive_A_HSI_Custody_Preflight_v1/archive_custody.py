"""Archive-only acceptance vocabulary. No bridge, clock, VM, pipe, or write capability."""
from dataclasses import dataclass
import re

ARCHIVE_SCOPE="ARCHIVED_FIXED_2000_A_TO_A"
RETURN="CUSTODY_OF_TWO_OLD_TOKENS_OBSERVED_UNCHANGED_A_ONLY"
A_H=2000
TIMER1_MODEL_CYCLES=16
RING_PC="dfcf"

def require(f,why):
    if not f:raise ValueError(why)

def exact_int(x,lo,hi,why):
    require(type(x) is int and lo<=x<=hi,why)
    return x

@dataclass(frozen=True)
class Epoch:
    source_sha256:str
    job_id:str
    run_id:str
    launcher_nonce:str

@dataclass(frozen=True)
class Input:
    epoch:Epoch
    ordinal:int
    group:int
    twice_pos:int
    tick:int
    pin:str
    level:int
    raw_t1:int

@dataclass(frozen=True)
class Capture:
    input:Input
    token:int
    native_enqueue_seq:int
    native_promote_seq:int
    native_promote_tick:int
    tags:int
    occupancy_role:str

@dataclass(frozen=True)
class Consume:
    epoch:Epoch
    token:int
    source_ordinal:int
    native_seq:int
    tick:int
    kind:str
    pc:str
    wsr:int
    hsi_register:int
    hold_valid_at_read:bool
    raw_t1:int
    tags:int
    store_opcode_seq:int
    ring_address:int
    ring_raw:int
    ring_token:int

@dataclass(frozen=True)
class Boundary:
    epoch:Epoch
    previous_group:int
    current_group:int
    origin:int
    prev_half:int
    next_half:int
    last_old_hsi_ordinal:int
    first_future_hsi_ordinal:int
    archived_mode:str
    # Archive A has no direct pending-register measurements at these five origins.
    # Raw flags are NOT used to infer a FIFO/hold result or served IRQ.
    irq_evidence:str
    native_order:tuple
    unobserved_capability_scope:str="FRESH_B_MIXED_AND_RETURN_UNAUTHORIZED"

def check_epoch(e):
    require(type(e) is Epoch and all(type(s) is str and re.fullmatch(p,s) for s,p in (
      (e.source_sha256,r"[0-9a-f]{64}"),(e.job_id,r"liverpmjob-[0-9a-f]{32}"),
      (e.run_id,r"liverpmrun-[0-9a-f]{32}"),(e.launcher_nonce,r"[0-9a-f]{48}"))),"CUSTODY_EPOCH_PROVENANCE")

def check_pin(x,e):
    require(type(x) is Input and x.epoch==e and x.pin in ("HSI1","P23"),"CUSTODY_NOT_SAME_EPOCH_PIN")
    exact_int(x.ordinal,1,5000,"CUSTODY_INPUT_ORD")
    exact_int(x.group,0,29,"CUSTODY_INPUT_GROUP")
    exact_int(x.twice_pos,2,232,"CUSTODY_INPUT_POSITION")
    exact_int(x.tick,0,5_401_019,"CUSTODY_INPUT_TICK")
    exact_int(x.level,0,1,"CUSTODY_INPUT_LEVEL")
    exact_int(x.raw_t1,0,65535,"CUSTODY_INPUT_T1")
    require((x.pin=="HSI1" and x.twice_pos%2==0 and x.level==((x.twice_pos//2)&1) or
             x.pin=="P23" and x.twice_pos==6 and x.level==0) and x.raw_t1==((x.tick//TIMER1_MODEL_CYCLES)&65535),"CUSTODY_PHASE_OR_T1")

def _check_archive_shape(b, pair, following_pins, consumption):
    """Private invariant helper: caller-supplied objects are not external authority.
    Only the source-pinned replay constructs accepted archive evidence. Never approves B.
    """
    require(type(b) is Boundary and b.archived_mode==ARCHIVE_SCOPE and
      b.irq_evidence=="NOT_SAMPLED_AT_PRIOR_ORIGIN" and
      b.unobserved_capability_scope=="FRESH_B_MIXED_AND_RETURN_UNAUTHORIZED","CUSTODY_SCOPE_MUST_STAY_ARCHIVED")
    check_epoch(b.epoch)
    required_roles=("HOLD_VALID","FIFO_HEAD")
    require(type(b.native_order) is tuple and b.native_order==required_roles and
            type(pair) is tuple and len(pair)==2 and type(consumption) is tuple and len(consumption)==2 and
            type(following_pins) is tuple and len(following_pins) in (4,5),"CUSTODY_EXACT_ROLES")
    h=exact_int(b.prev_half,2000,2000,"CUSTODY_NEVER_AUTHORIZE_NEW_RATE")
    exact_int(b.next_half,h,h,"CUSTODY_NEVER_AUTHORIZE_NEW_RATE")
    g=exact_int(b.current_group,2,6,"CUSTODY_PRIOR_OBSERVED_GROUPS_ONLY")
    exact_int(b.origin,0,5_401_019,"CUSTODY_ORIGIN_TYPE")
    require(type(b.previous_group) is int and b.previous_group==g-1 and b.origin==120_000+g*120*h,
            "CUSTODY_ORIGIN_SOURCE")
    prev=exact_int(b.last_old_hsi_ordinal,1,5000,"CUSTODY_OLD_EVENT_ORDINAL")
    nxt=exact_int(b.first_future_hsi_ordinal,2,5000,"CUSTODY_FUTURE_EVENT_ORDINAL")
    require(nxt==prev+1,"CUSTODY_EDGE_ORDINAL_GAP")
    q=set(); seq1=0;read1=0; step1=0;time1=b.origin;ring1=None;p0=0
    for j,c in enumerate(pair):
        require(type(c) is Capture and c.occupancy_role==required_roles[j] and type(c.tags) is int and c.tags==4,"CUSTODY_TOKEN_ROLE")
        x=c.input;check_pin(x,b.epoch)
        k=(114,116)[j]
        require(x.pin=="HSI1" and (x.group,x.twice_pos,x.tick,x.ordinal)==(g-1,2*k,b.origin-(120-k)*h,prev-2+2*j),
                "CUSTODY_OLD_INPUT_TIMESTAMP_SOURCE")
        token=exact_int(c.token,1,5000,"CUSTODY_TOKEN_ID")
        require(token not in q,"CUSTODY_DUPLICATE_TOKEN");q.add(token)
        cseq=exact_int(c.native_enqueue_seq,seq1+1,70000,"CUSTODY_ENQUEUE_ORDER")
        seq1=cseq
        promo=exact_int(c.native_promote_seq,max(cseq,read1)+1,70000,"CUSTODY_PROMOTE_ORDER")
        pt=exact_int(c.native_promote_tick,(x.tick+1 if j==0 else time1+1),5_401_019,"CUSTODY_PROMOTE_TIME")
        require((not j and pt<b.origin) or (j==1 and pt>b.origin and p0<cseq),"CUSTODY_BOUNDARY_OCCUPANCY")
        p0=promo
        r=consumption[j]
        require(type(r) is Consume and r.epoch==b.epoch and type(r.token) is int and r.token==token and
                type(r.source_ordinal) is int and r.source_ordinal==x.ordinal and r.kind=="ACTUAL_GUEST_HSI_TIME_READ" and
                r.pc==RING_PC and type(r.wsr) is int and r.wsr==0 and type(r.hsi_register) is int and r.hsi_register==4 and r.hold_valid_at_read is True,
                "CUSTODY_NATIVE_POP_AUTHORITY")
        read1=exact_int(r.native_seq,max(read1,promo)+1,70000,"CUSTODY_NATIVE_POP_ORDER")
        time1=exact_int(r.tick,max(time1,pt)+1,b.origin+5*h-1,"CUSTODY_POP_WINDOW")
        step1=exact_int(r.store_opcode_seq,step1+1,70000,"CUSTODY_NATIVE_STORE_ORDER")
        addr=exact_int(r.ring_address,0x2c,0x2e,"CUSTODY_ARCHIVED_RING_ADDRESS")
        require((j==0 and addr==0x2c or j==1 and addr==ring1+2) and
                exact_int(r.raw_t1,x.raw_t1,x.raw_t1,"CUSTODY_READ_RAW")==
                exact_int(r.ring_raw,x.raw_t1,x.raw_t1,"CUSTODY_RING_RAW") and
                exact_int(r.tags,4,4,"CUSTODY_READ_TAG")==c.tags and
                exact_int(r.ring_token,token,token,"CUSTODY_RING_TOKEN")==token,"CUSTODY_NATIVE_RING_MISMATCH")
        ring1=addr
    expected=[("HSI1",2,1),("HSI1",4,0),("HSI1",6,1)]
    if g&1:expected.append(("P23",6,0))  # Exact equal-tick order, without counting it as a crank edge.
    expected.append(("HSI1",8,0))
    require(len(expected)==len(following_pins),"CUSTODY_P23_SEPARATE_ORDINAL")
    for j,(x,(pin,pos,level)) in enumerate(zip(following_pins,expected,strict=True)):
        check_pin(x,b.epoch)
        require((x.ordinal,x.group,x.pin,x.twice_pos,x.tick,x.level)==(nxt+j,g,pin,pos,b.origin+pos*h//2,level),
                "CUSTODY_NEXT_FOUR_UNCHANGED_EDGES")
    require(consumption[0].tick>following_pins[-1].tick,"CUSTODY_DONT_INFER_DRAIN_BEFORE_FIRST_EDGE")
    return {"status":RETURN,"group":g,"model_origin":b.origin,"old_tokens":[p.token for p in pair],
            "native_pop_ticks":[p.tick for p in consumption],"unchanged_next_A_hsi_edges_before_first_old_pop":4,
            "pending_bits_observed_here":False,"mixed_sector_qualified":False,"native_B_qualified":False,
            "allows_live_switch":False,"new_VM_runs":0,"transport":"NONE"}
