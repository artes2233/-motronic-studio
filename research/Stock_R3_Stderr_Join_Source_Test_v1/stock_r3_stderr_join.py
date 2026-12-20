"""Proposed trusted host-side R3 observer. Not a transport; accepts no public input."""
from dataclasses import dataclass
import json
import os
import re
import stat

FIELDS=("ADC0","ADC2","ADC3","ADC6","MUX0","MUX1")
ROM="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
HOST="STOCK_B25_R3_HOST_PLANT_ONLY"
NATIVE="QUALIFIED_STOCK_B25_R3_NATIVE"
FRAME="QUALIFIED_STOCK_B25_R3_READ_ONLY"
U=re.compile(rb"(?:0|[1-9][0-9]{0,9})\Z")

class NoWitness(ValueError): pass
def check(x,why):
    if not x:raise NoWitness(why)
def num(x,lo,hi):return type(x) is int and lo<=x<=hi
def sha(x):return type(x) is str and re.fullmatch(r"[0-9a-f]{64}",x)

@dataclass(frozen=True)
class Lane:
    run_id:str
    epoch:int
    worker_sha256:str
    boot_sha256:str
    rom_sha256:str=ROM
    mask_sha256:str=MASK
    def __post_init__(self):
        check(type(self.run_id) is str and re.fullmatch(r"[0-9a-f]{32}",self.run_id)
              and type(self.epoch) is int and self.epoch==1 and sha(self.worker_sha256) and sha(self.boot_sha256)
              and self.rom_sha256==ROM and self.mask_sha256==MASK,"NOT_ADMITTED_STOCK_R3_LANE")

class PrivateStderr:
    """Independent read descriptor for the same inode opened by the trusted host."""
    def __init__(self,writer,path):
        w=os.fstat(writer.fileno())
        fd=os.open(path,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW)
        try:
            r=os.fstat(fd)
            check(stat.S_ISREG(r.st_mode) and (r.st_dev,r.st_ino)==(w.st_dev,w.st_ino)
                  and r.st_nlink==1 and not(r.st_mode&0o077) and r.st_size==0,"NOT_NEW_PRIVATE_STDERR")
        except BaseException:
            os.close(fd);raise
        self.reader=os.fdopen(fd,"rb",buffering=0)
        self.suffix=b""
        self.total=0

    def read_complete(self):
        # A regular file cannot block waiting for bytes; an incomplete line is held, never inferred.
        got=self.reader.read(64*1024)
        self.total+=len(got)
        check(self.total<=2*1024*1024,"STDERR_BOUNDED")
        parts=(self.suffix+got).split(b"\n")
        self.suffix=parts.pop()
        check(len(self.suffix)<=1024 and all(len(line)<=1024 for line in parts),"STDERR_LINE_BOUNDED")
        return parts

    def close(self):self.reader.close()

class Join:
    """One event per slot. No positive display before both independent samples match."""
    def __init__(self,lane,stderr,jobs):
        check(isinstance(lane,Lane) and isinstance(stderr,PrivateStderr),"NOT_TRUSTED_HOST_BINDING")
        self.lane,self.stderr=lane,stderr
        self.jobs=dict(jobs)
        check(1<=len(self.jobs)<=8 and all(type(k) is str and (v is None or v in FIELDS) for k,v in self.jobs.items()),"UNQUALIFIED_JOBS")
        self.closed=False
        self.slot=0
        self.pending=self.echo=self.latest=None

    def terminate(self):
        self.closed=True
        self.pending=self.echo=self.latest=None

    def arm(self,host):
        try:
            check(not self.closed and self.pending is None and host.get("scope")==HOST and host.get("run_id")==self.lane.run_id
                  and host.get("state")=="HOST_PLANT_STEP" and host.get("native_applied") is False and host.get("actual_native_tick") is None,
                  "FOREIGN_OR_STALE_HOST")
            row=host["sample"];slot=host["slot"];tick=host["host_plant_tick"];seq=host["seq"]
            adc=row["raw_virtual_analog_inputs"];rpm=row["model_rpm_milli_to_crank"]
            check(self.slot<120 and num(slot,self.slot,self.slot) and row["slot"]==slot and num(seq,0,120)
                  and num(tick,19680000+slot*2000000,19680000+slot*2000000)
                  and row["scheduled_model_input_tick"]==tick and host["target_tick"]==tick
                  and num(rpm,0,6800000) and set(adc)==set(FIELDS) and all(num(adc[k],0,1023) for k in FIELDS)
                  and row["phase_input_enabled"] is True and row["reference_phase_clock_fixture"] is False,
                  "HOST_PAYLOAD_NOT_IN_WARM_STOCK_PROFILE")
            self.pending=(slot,seq,tick,rpm,tuple(adc[k] for k in FIELDS))
            self.echo=self.latest=None
        except Exception:
            self.terminate();raise

    def _drain(self):
        for row in self.stderr.read_complete():
            if row.startswith((b"VM_FAULT,",b"MODEL_END,",b"Time limit:")):
                self.terminate()
                return
            if not row.startswith(b"PLANT_APPLIED"):
                continue
            f=row.split(b",")
            check(f[0]==b"PLANT_APPLIED" and len(f)==14 and all(U.fullmatch(x) for x in f[1:])
                  and self.pending is not None and self.echo is None,"MALFORMED_DUPLICATE_OR_UNARMED_ECHO")
            slot,t,actual,rpm,half,phase,ref,*v=map(int,f[1:])
            want_slot,_,want_t,want_rpm,want=self.pending
            check(slot==want_slot and t==want_t and 0<=actual-t<256 and rpm==want_rpm and tuple(v)==want
                  and half==(0 if rpm<40000 else (4_000_000_000+rpm//2)//rpm)
                  and (phase,ref)==(1,0),"WRONG_NATIVE_SLOT_TICK_OR_RAW")
            self.echo=actual

    def received(self, row, *, committed_now, complete_and_fresh):
        """Call only in the trusted existing DME31 parser's FRESH branch.
        Any unjoined candidate returns UNKNOWN; no networking, bytes sent or new query.
        """
        try:
            check(not self.closed,"TERMINATED")
            self._drain()
            check(not self.closed and self.pending is not None and self.echo is not None,"NATIVE_ECHO_UNAVAILABLE")
            slot,seq,tick,rpm,v=self.pending
            job=row["job"]
            check(job in self.jobs and complete_and_fresh is True and row["epoch"]==self.lane.epoch
                  and row["slot"]==slot and row["request_tick"]==tick+320000
                  and self.echo<row["request_tick"]<row["response_tick"]<tick+2000000
                  and row["response_tick"]==committed_now and num(row["sequence"],0,255)
                  and num(row["raw"],0,1023 if self.jobs[job] else 255),"DME31_NOT_FRESH_SAME_SLOT")
            k=self.jobs[job]
            if k is not None:
                check(row["raw"]==v[FIELDS.index(k)],"DME31_RAW_NOT_NATIVELY_APPLIED")
            self.latest={"state":"NATIVE_SAMPLE","source":FRAME,"run_id":self.lane.run_id,"epoch":self.lane.epoch,
                "rom_sha256":self.lane.rom_sha256,"mask_sha256":self.lane.mask_sha256,
                "worker_sha256":self.lane.worker_sha256,"boot_sha256":self.lane.boot_sha256,
                "slot":slot,"input_seq":seq,"scheduled_model_input_tick":tick,"actual_native_tick":self.echo,
                "request_tick":row["request_tick"],"response_tick":row["response_tick"],"model_rpm_milli":rpm,
                "raw_virtual_analog_inputs":dict(zip(FIELDS,v)),"phase_input_enabled":True,
                "reference_phase_clock_fixture":False,"job":job,"raw":row["raw"],"raw_encoding":"RAW10" if k else "RAW8"}
            self.slot+=1
            self.pending=self.echo=None
            return json.loads(json.dumps(self.latest))
        except Exception as e:
            self.terminate()
            return {"state":"UNKNOWN","run_id":self.lane.run_id,"epoch":self.lane.epoch,
                    "blocker":str(e) if isinstance(e,NoWitness) else "MALFORMED_TRUSTED_HOST_METADATA"}
