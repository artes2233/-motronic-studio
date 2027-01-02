"""Run three exact local archive images, do not change them or the engine gate."""
import hashlib,json,pathlib,re,subprocess,sys
worker,root,roms=map(pathlib.Path,sys.argv[1:4])
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
catalog=json.loads((root/'docs/blocks/maps_m17.json').read_text())['layouts']
defs=next(l for l in catalog if l['id']=='m17_660')['items']
expected=sorted([(m['at'],m['rows']*m['cols']) for m in defs]+[(0x5324,5)])
src=(root/'tools/worker12/late_m173_map_bodies.hpp').read_text()
actual=[(int(a,16),int(b)) for a,b in re.findall(r'\{0x([a-f\d]+),(\d+)\}',src)]
assert actual==expected and len(actual)==219
assert all(a+n<=b for (a,n),(b,_) in zip(actual,actual[1:]))
for name,board in [('KAT.BIN','660'),('M43.BIN','661'),('M43_KAT.BIN','661')]:
    f=roms/name; before=digest(f)
    cmd=[str(worker.resolve()),'--rom',str(f),'--mask',str(root/'firmware/m17/mask.bin'),'--m173-board',board]
    process=subprocess.run(cmd,input='M173_MAP_READS\nRUN_CPU_STEPS 100\nM173_MAP_READS\nM173_PORT_OBS\nSTART_ENGINE\nBYE\n',text=True,capture_output=True,check=True,timeout=30)
    out=process.stdout.splitlines()
    reports=[s for s in out if s.startswith('M173_MAP_READS ')]
    assert len(reports)==2 and 'instructions=0 cycles=0' in reports[0] and 'instructions=12 cycles=18' in reports[1],out
    assert 'stop=EXTERNAL_OUTPUT_UNMODELED' in reports[1]
    assert all('sha256='+before in s and 'board='+board in s and 'cells=NONE count=0' in s and 'source=CPU_MOVC_COVERAGE scope=RESET_TO_STATUS' in s and 'engine=NOT_RUN live_cursor=UNAVAILABLE' in s for s in reports)
    assert not any(s.startswith('FRAME') for s in out) and 'ERR late_m173_engine_unavailable' in out and digest(f)==before
    pins=[s for s in out if s.startswith('M173_PORT_OBS ')]
    assert len(pins)==1 and 'source=CPU_PIN_LATCH scope=RESET_TO_STATUS' in pins[0] and 'sha256='+before in pins[0] and 'board='+board in pins[0]
    assert 'instructions=12 cycles=18' in pins[0] and 'p12=0/0/0/0 p13=0/0/0/0 p15=0/0/0/0' in pins[0] and 'stop=EXTERNAL_OUTPUT_UNMODELED' in pins[0]
    assert 'engine=NOT_RUN s500=UNAVAILABLE physical_spark=UNAVAILABLE' in pins[0]
    print(name,reports[1],pins[0])
