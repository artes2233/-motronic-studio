"""Synthetic stderr/decoder fixture; must not be described as native execution."""
import os, tempfile
from pathlib import Path
from stock_r3_stderr_join import Join, Lane, PrivateStderr, HOST
def exercise(case):
 with tempfile.TemporaryDirectory() as t:
  p=Path(t)/"native.log"
  with os.fdopen(os.open(p,os.O_WRONLY|os.O_EXCL|os.O_CREAT,0o600),"wb",buffering=0) as w:
   read=PrivateStderr(w,p)
   try:
    lane=Lane("a"*32,1,"b"*64,"c"*64)
    j=Join(lane,read,{"TEST_ADC2":"ADC2"})
    a=[10,210,515,20,824,512]; tick=19680000
    h={"run_id":lane.run_id,"scope":HOST,"state":"HOST_PLANT_STEP","native_applied":False,"actual_native_tick":None,
       "slot":0,"seq":1,"host_plant_tick":tick,"target_tick":tick,"sample":{"slot":0,"scheduled_model_input_tick":tick,
       "model_rpm_milli_to_crank":800000,"raw_virtual_analog_inputs":dict(zip(("ADC0","ADC2","ADC3","ADC6","MUX0","MUX1"),a)),
       "phase_input_enabled":True,"reference_phase_clock_fixture":False}}
    if case=="foreign":
     h["run_id"]="9"*32
     try:j.arm(h)
     except ValueError as e:
      assert str(e)=="FOREIGN_OR_STALE_HOST" and j.closed;return
     raise AssertionError
    j.arm(h)
    line="PLANT_APPLIED,0,19680000,19680003,800000,5000,1,0,"+",".join(map(str,a))
    w.write((line[:30]).encode());j._drain()
    assert j.echo is None
    if case!="partial":
     if case=="bad_raw":line=line.replace(",210,",",209,")
     w.write((line[30:]+"\n").encode())
    if case=="terminal":w.write(b"MODEL_END,1\n")
    row={"slot":0,"epoch":2 if case=="epoch" else 1,"job":"TEST_ADC2","request_tick":20000000,
         "response_tick":20085000,"sequence":2,"raw":211 if case=="bad_diag" else 210}
    x=j.received(row,committed_now=20085000,complete_and_fresh=case!="not_fresh")
    if case=="ok":
     assert x["state"]=="NATIVE_SAMPLE" and x["actual_native_tick"]==19680003 and x["raw"]==210
     assert j.received(row,committed_now=20085000,complete_and_fresh=True)["state"]=="UNKNOWN"
    else:assert x["state"]=="UNKNOWN" and j.closed and j.latest is None
   finally:read.close()
cases=["ok","partial","foreign","bad_raw","epoch","bad_diag","not_fresh","terminal"]
for case in cases:exercise(case)
print("PASS_SYNTHETIC_STDERR_JOIN_ONLY",len(cases),','.join(cases),"guest_started=false")
