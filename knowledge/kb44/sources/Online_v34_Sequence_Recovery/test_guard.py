from guard import *
import csv,itertools,json
from pathlib import Path
counts={}
def check(k,cond):
    assert cond,k; counts[k]=counts.get(k,0)+1

def ready(lifetime=None):
    h=Host(lifetime); e=Endpoint(); assert e.drain(0) and h.connect(0,e); return h,e

for f in sorted(Path('inputs').glob('*.csv')):
    with f.open() as src: rows=list(csv.DictReader(src,delimiter=';'))
    blocks=[(int(t),list(rs)) for t,rs in itertools.groupby(rows,key=lambda r:r['response_cycle'])]
    assert len(blocks)==339
    for bound in [None, 4_000_000]:
        h,e=ready(bound); completed=0; previous=blocks[0][0]-4_000_000
        for t,rs in blocks:
            a=int(rs[0]['address'],16); data=bytes(int(r['value'],16) for r in rs)
            # Conservative synthetic issue just after preceding response.
            # Not captured request time; 4M is a test assumption.
            p=h.issue(previous+1,a,len(data))
            if not p: break
            check('archived_payload',h.response(t,frame(p,data)))
            check('archived_values',all(h.cells[a+i][0]==v for i,v in enumerate(data)))
            completed+=1; previous=t
        check('unknown_bound_stops_before_wrap' if bound is None else 'conditional_bounded_replay',completed==(128 if bound is None else 339))
        if bound is None: check('wrap_invalidates',not h.cells and not h.active)

# Exercise exact expiry boundary, both previous seq reuse and pending timeout.
for gap in [0,1,99,100,101,1000]:
    h,e=ready(100)
    p=h.issue(1,0x4000,1); assert p and h.response(2,frame(p,[1])); h.next_seq=2 # inject reused seq, isolated unit test
    p=h.issue(2+gap,0x4001,1)
    check('reuse_boundary',bool(p)==(2+gap>101))
for dt in range(0,103):
    h,e=ready(100);p=h.issue(10,0x4000,1)
    check('deadline_boundary',h.response(10+dt,frame(p,[2]))==(dt<=100))

# Reset/reconnect under each possible old response truncation, queue delay, and
# time ordering. Explicit old producer handle cannot publish into new endpoint.
for n in range(1,25):
  for cut in range(n+5):
    h,e=ready(); p=h.issue(1,0x4000,n); old=frame(p,[0x11]*n); g=e.generation
    assert e.enqueue(g,100,old[:cut]); assert e.enqueue(g,500,old[cut:]); h.fail();e.close(10)
    check('undrained_reconnect_denied',not h.connect(11,e));check('drain',e.drain(12));check('isolated_reconnect',h.connect(13,e))
    p=h.issue(14,0x4000,n);check('old_producer_rejected',not e.enqueue(g,999,old));check('old_queue_empty',not e.q)
    check('new_write',h.write(15,0x4000,0x77));check('fresh_response',h.response(16,frame(p,[0x22]*n)))
    check('write_precedence',h.cells[0x4000]==(0x77,True,15));check('remaining_seed',all(h.cells[0x4000+i][0]==0x22 for i in range(1,n)))
    check('duplicate_response_denied',not h.response(17,frame(p,[0x22]*n)) and not h.cells)
# Faults in length, type, seq, terminator and partial frames.
for n in range(1,25):
  for index in [0,1,2,n+3]:
    for mask in [1,2,128,255]:
      h,e=ready();p=h.issue(1,0x4000,n);b=bytearray(frame(p,[0]*n));b[index]^=mask
      check('header_fault',not h.response(2,bytes(b)) and not h.cells)
  for cut in range(n+4):
    h,e=ready();p=h.issue(1,0x4000,n)
    check('truncated_frame',not h.response(2,frame(p,[0]*n)[:cut]) and not h.cells)
# Unavoidable ambiguity if underlying isolation/bound violated: demonstrate explicitly.
h,e=ready(100);p=h.issue(1,0x4000,1);old=frame(p,[0x11]);assert h.response(2,old);h.next_seq=2;p=h.issue(102,0x4001,1)
check('violated_bound_negative_control',h.response(103,old) and h.cells[0x4001][0]==0x11)
print(json.dumps({'checks':counts,'total':sum(counts.values()),'status':'PASS','scope':'offline model; negative control must accept stale data when transport contract violated'},indent=2))
