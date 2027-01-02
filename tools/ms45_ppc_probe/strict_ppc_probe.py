#!/usr/bin/env python3
"""Read-only, conditional MS45 external-flash prefix; NOT a complete MPC555 ECU.

The small independent integer preflight tracks known registers and written RAM.
Only supported, fully bounded instructions are sent to an independently pinned
Unicorn PPC32 engine. No MMIO, transport, physical memory or flash modification.
"""
import argparse, hashlib, json
from pathlib import Path
from unicorn import Uc, UcError, UC_ARCH_PPC, UC_MODE_PPC32, UC_MODE_BIG_ENDIAN
from unicorn import UC_PROT_READ, UC_PROT_WRITE, UC_PROT_EXEC
from unicorn import UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ, UC_HOOK_MEM_INVALID
from unicorn.ppc_const import (UC_CPU_PPC32_603, UC_PPC_REG_PC, UC_PPC_REG_0,
                               UC_PPC_REG_LR, UC_PPC_REG_CTR, UC_PPC_REG_CR)
import unicorn
from mpiosm import (MPIOSM, DR as MPIOSM_DR, DDR as MPIOSM_DDR,
                    TPCR as MPIOSM_TPCR, KnownBits, Unavailable, observe_halfword)

SHA = "dbb3b51dc8a01868cf811fcfddbf9f447a49f91bb52add88e05c5ed8c9a81d4b"
BASE, SIZE = 0xFFF00000, 0x100000
ENTRY = BASE + 0x100
# MPC555 ISB=0 candidate: 26 KiB SRAM; no initial bytes are assumed.
RAM_LO, RAM_HI = 0x003F9800, 0x00400000
MASK = 0xffffffff
RSR = 0x002FC288
# Explicit conditional reset histories, not values read from a physical ECU.
RESET_SCENARIOS = {"POR_DEFAULT":0x0038, "EXTERNAL_HRESET_WITH_UNCLEARED_POR_FLAGS":0x8038}

class Stop(Exception):
    def __init__(self, reason, detail=None):
        self.reason, self.detail = reason, detail

def sx(x, n):
    return x - (1 << n) if x & (1 << (n-1)) else x

def inside(addr, size, lo, hi):
    return lo <= addr and size > 0 and addr + size <= hi

class Strict:
    def __init__(self, rom, reset_source=None):
        self.rom = rom
        self.pc = ENTRY
        self.reg = [None] * 32
        self.lr = self.ctr = None
        self.cr = {}  # CR bit numbers; SO remains unknown
        self.ram = {}  # missing byte != known zero; None is an opaque saved byte
        self.rom_reads = self.ram_reads = self.ram_writes = 0
        self.trace = []
        self.pending_write = None
        self.pending_read = None
        self.reset_source=reset_source
        self.rsr_value=RESET_SCENARIOS[reset_source] if reset_source else None
        self.rsr_reads=self.rsr_writes=0
        # Documented component reset candidate; no board pad observation.
        # This object is used ONLY to classify the actual blocked access.
        self._gpio=MPIOSM()
        self.gpio_boundary=None

    def g(self, i):
        return self.reg[i]

    def known(self, v, role):
        if v is None:
            raise Stop("UNKNOWN_STATE", role)
        return v

    def addr(self, ra, d):
        return ((0 if ra == 0 else self.known(self.g(ra), "address GPR")) + d) & MASK

    def read(self, a, n, fetch=False):
        if a % n:
            raise Stop("UNALIGNED_ACCESS", {"address":hex(a),"width":n})
        if inside(a,n,BASE,BASE+SIZE):
            if not fetch:
                self.rom_reads += 1
                self.pending_read=(a,n)
            return int.from_bytes(self.rom[a-BASE:a-BASE+n],"big")
        if not fetch and a==RSR and n==2 and self.rsr_value is not None:
            self.pending_read=(a,n)
            self.rsr_reads+=1
            return self.rsr_value
        if not fetch and a==MPIOSM_DR and n==2:
            intent=observe_halfword(self._gpio,a,n)
            self.gpio_boundary=intent.report()
            self.gpio_boundary.update({
                "status":"BOARD_PAD_OBSERVATION_UNAVAILABLE",
                "model":"CONDITIONAL_RESET_COMPONENT",
                "direction_candidate":self._gpio.read16(MPIOSM_DDR),
                "pinmux_candidate":self._gpio.read16(MPIOSM_TPCR),
                "silicon":self._gpio.silicon.value,
                "native_response_supplied":False,
            })
            # Deliberately never supply a result to the exact ROM, even
            # if a separate component can compute complete synthetic input.
            # A board source and pinmux for this exact HW/revision/run must
            # be qualified separately before any native continuation.
            raise Stop("UNMODELED_READ", {"address":hex(a),"width":n})
        if not fetch and inside(a,n,RAM_LO,RAM_HI):
            if any(a+i not in self.ram for i in range(n)):
                raise Stop("UNINITIALIZED_SRAM", {"address":hex(a),"width":n})
            self.ram_reads += 1
            self.pending_read=(a,n)
            bb=[self.ram[a+i] for i in range(n)]
            return None if None in bb else int.from_bytes(bytes(bb),"big")
        raise Stop("UNMODELED_FETCH" if fetch else "UNMODELED_READ", {"address":hex(a),"width":n})

    def write(self,a,n,v):
        if a % n:
            raise Stop("UNALIGNED_ACCESS", {"address":hex(a),"width":n})
        if a==RSR and n==2 and self.rsr_value is not None:
            # Table 7-3: sticky flags are write-one-to-clear. For the two
            # explicit reset histories RSRK is open from POR (section 8.9.3.2),
            # with no intervening key access, and reserved bits stay zero.
            v=self.known(v,"RSR bus write")
            self.rsr_value &= ~(v&0xfff8)
            self.pending_write=(a,n,v)
            self.rsr_writes+=1
            return
        if not inside(a,n,RAM_LO,RAM_HI):
            raise Stop("ROM_WRITE_REJECTED" if inside(a,n,BASE,BASE+SIZE) else "UNMODELED_WRITE", {"address":hex(a),"width":n})
        bb=[None]*n if v is None else list((v & ((1<<(8*n))-1)).to_bytes(n,"big"))
        for i,x in enumerate(bb):
            self.ram[a+i]=x
        self.pending_write=(a,n,v)
        self.ram_writes += 1

    def condition(self,bo,bi):
        # Only documented non-CTR branch forms are supported here.
        if bo==20:
            return True
        if bo in (4,12):
            bit=self.known(self.cr.get(bi),"branch CR bit")
            return bit == (bo==12)
        raise Stop("UNSUPPORTED_BRANCH_OPTION",bo)

    def compare(self,bf,a,b,signed):
        a=self.known(a,"compare lhs")
        b=self.known(b,"compare rhs")
        if signed:
            a,b=sx(a,32),sx(b,32)
        for i,v in enumerate((a<b,a>b,a==b)):
            self.cr[4*bf+i]=int(v)
        self.cr.pop(4*bf+3,None) # XER[SO] is unknown at entry.

    def step(self):
        self.pending_write=None
        self.pending_read=None
        pc=self.pc
        w=self.read(pc,4,fetch=True)
        op=w>>26
        rt=(w>>21)&31; ra=(w>>16)&31; rb=(w>>11)&31
        imm=w&0xffff; d=sx(imm,16)
        nxt=(pc+4)&MASK
        name=""
        if op in (14,15):
            x=0 if ra==0 else self.g(ra)
            self.reg[rt]=None if x is None else (x+(d<<(16 if op==15 else 0)))&MASK
            name="addis" if op==15 else "addi"
        elif op in (24,25):
            x=self.g(rt)
            self.reg[ra]=None if x is None else x|(imm<<(16 if op==25 else 0))
            name="oris" if op==25 else "ori"
        elif op==21:
            sh=(w>>11)&31; mb=(w>>6)&31; me=(w>>1)&31
            mask=sum(1<<(31-i) for i in range(32) if (mb<=i<=me if mb<=me else i>=mb or i<=me))
            x=self.g(rt)
            v=None if x is None else (((x<<sh)|(x>>(32-sh)))&MASK)&mask
            self.reg[ra]=v
            if w&1: self.compare(0,v,0,True)
            name="rlwinm"
        elif op==18:
            delta=sx(w&0x03fffffc,26)
            if w&1: self.lr=nxt
            nxt=((0 if w&2 else pc)+delta)&MASK
            name="b"
        elif op==16:
            yes=self.condition(rt,ra)
            if w&1: self.lr=nxt
            if yes: nxt=((0 if w&2 else pc)+sx(w&0xfffc,16))&MASK
            name="bc"
        elif op==19 and ((w>>1)&1023) in (16,528):
            xo=(w>>1)&1023
            yes=self.condition(rt,ra)
            target=self.lr if xo==16 else self.ctr
            if w&1: self.lr=nxt
            if yes: nxt=self.known(target,"indirect branch target")&~3
            name="bclr" if xo==16 else "bcctr"
        elif op==31 and ((w>>1)&1023) in (339,467):
            xo=(w>>1)&1023
            spr=ra|(rb<<5)
            if spr not in (8,9): raise Stop("UNMODELED_SPR",spr)
            if xo==339: self.reg[rt]=self.lr if spr==8 else self.ctr
            elif spr==8: self.lr=self.g(rt)
            else: self.ctr=self.g(rt)
            name="mfspr" if xo==339 else "mtspr"
        elif op in (10,11):
            if w&(1<<21): raise Stop("UNSUPPORTED_64BIT_COMPARE")
            self.compare((w>>23)&7,self.g(ra),d&MASK if op==11 else imm,op==11)
            name="cmpi" if op==11 else "cmpli"
        elif op==31 and ((w>>1)&1023) in (0,32):
            if w&(1<<21): raise Stop("UNSUPPORTED_64BIT_COMPARE")
            xo=(w>>1)&1023
            self.compare((w>>23)&7,self.g(ra),self.g(rb),xo==0)
            name="cmp" if xo==0 else "cmpl"
        elif op in (32,33,34,35,40,41,42,43):
            n=4 if op in (32,33) else 1 if op in (34,35) else 2
            if op&1 and (ra==0 or ra==rt): raise Stop("INVALID_UPDATE_FORM")
            a=self.addr(ra,d)
            v=self.read(a,n)
            if v is not None and op in (42,43): v=sx(v,16)&MASK
            self.reg[rt]=v
            if op&1: self.reg[ra]=a
            name="load"
        elif op in (36,37,38,39,44,45):
            n=4 if op in (36,37) else 1 if op in (38,39) else 2
            if op&1 and ra==0: raise Stop("INVALID_UPDATE_FORM")
            a=self.addr(ra,d)
            self.write(a,n,self.g(rt))
            if op&1: self.reg[ra]=a
            name="store"
        else:
            raise Stop("UNSUPPORTED_INSTRUCTION", {"opcode":op})
        self.pc=nxt
        self.trace.append((pc,name,nxt))
        return pc,w

def verified_run(rom, poison, reset_source=None):
    s=Strict(rom,reset_source)
    # 603 is a generic instruction-level cross-check, NOT the MPC555 model.
    uc=Uc(UC_ARCH_PPC, UC_MODE_PPC32|UC_MODE_BIG_ENDIAN)
    uc.ctl_set_cpu_model(UC_CPU_PPC32_603)
    uc.mem_map(BASE,SIZE)
    uc.mem_write(BASE,rom)
    uc.mem_protect(BASE,SIZE,UC_PROT_READ|UC_PROT_EXEC)
    page_lo=RAM_LO&~0xfff
    uc.mem_map(page_lo,RAM_HI-page_lo,UC_PROT_READ|UC_PROT_WRITE)
    uc.mem_write(page_lo,bytes([poison&255])*(RAM_HI-page_lo))
    if reset_source:
        uc.mem_map(RSR&~0xfff,0x1000,UC_PROT_READ|UC_PROT_WRITE)
        uc.mem_write(RSR,s.rsr_value.to_bytes(2,"big"))
    # Poison only unconstrained state; the independent tracker forbids reliance
    # on it for addresses, branching or comparison.
    for i in range(32): uc.reg_write(UC_PPC_REG_0+i,(poison+i*0x10101)&MASK)
    uc.reg_write(UC_PPC_REG_LR,poison)
    uc.reg_write(UC_PPC_REG_CTR,poison)
    uc.reg_write(UC_PPC_REG_CR,poison)
    writes=[]; reads=[]; invalid=[]
    def hook_write(_,access,a,n,v,ud):
        writes.append((a,n,v&((1<<(8*n))-1)))
    def hook_read(_,access,a,n,v,ud):
        reads.append((a,n))
    def hook_invalid(_,access,a,n,v,ud):
        invalid.append((a,n))
        return False
    uc.hook_add(UC_HOOK_MEM_WRITE,hook_write)
    uc.hook_add(UC_HOOK_MEM_READ,hook_read)
    uc.hook_add(UC_HOOK_MEM_INVALID,hook_invalid)
    reason=None;detail=None;stop_pc=None
    for _ in range(128):
        stop_pc=s.pc
        try:
            pc,_=s.step()
        except Stop as exc:
            reason,detail=exc.reason,exc.detail
            break
        writes.clear();reads.clear();invalid.clear()
        try:
            uc.emu_start(pc,0,count=1)
        except UcError as exc:
            raise AssertionError(f"generic PPC engine disagreed at {pc:#x}: {exc}") from exc
        if invalid: raise AssertionError("unexpected generic engine memory access")
        assert reads==([s.pending_read] if s.pending_read else []), f"unexpected data read at {pc:#x}"
        assert uc.reg_read(UC_PPC_REG_PC)==s.pc, f"PC mismatch at {pc:#x}"
        for i,v in enumerate(s.reg):
            if v is not None: assert uc.reg_read(UC_PPC_REG_0+i)==v, f"GPR{i} mismatch at {pc:#x}"
        for reg,v in ((UC_PPC_REG_LR,s.lr),(UC_PPC_REG_CTR,s.ctr)):
            if v is not None: assert uc.reg_read(reg)==v, f"SPR mismatch at {pc:#x}"
        cr=uc.reg_read(UC_PPC_REG_CR)
        for bit,v in s.cr.items(): assert ((cr>>(31-bit))&1)==v, f"CR mismatch at {pc:#x}"
        if s.pending_write:
            a,n,v=s.pending_write
            assert [(aa,nn) for aa,nn,_ in writes]==[(a,n)], f"unexpected write at {pc:#x}"
            if v is not None:
                assert int.from_bytes(uc.mem_read(a,n),"big")==v&((1<<(8*n))-1)
            if a==RSR:
                # Independently verify the actual bus write first, then reflect
                # documented sticky-register behavior in the comparison core.
                uc.mem_write(RSR,s.rsr_value.to_bytes(2,"big"))
        else: assert not writes, f"unexpected write at {pc:#x}"
    else: reason="STEP_LIMIT"
    assert bytes(uc.mem_read(BASE,SIZE))==rom, "mapped ROM changed"
    saved=None
    if reset_source:
        loc=0x003fa0a0  # observed normal scratch RAM save in exact prefix
        if all(s.ram.get(loc+i) is not None for i in range(2)):
            saved=int.from_bytes(bytes(s.ram[loc+i] for i in range(2)),"big")
    return {"reset_source":reset_source,"rsr_initial":RESET_SCENARIOS.get(reset_source),
            "rsr_final":s.rsr_value,"rsr_reads":s.rsr_reads,"rsr_writes":s.rsr_writes,"rsr_saved":saved,
            "reason":reason,"detail":detail,"stop_pc":hex(stop_pc),
            "executed":len(s.trace),"rom_reads":s.rom_reads,
            "sram_reads":s.ram_reads,"sram_writes":s.ram_writes,
            "rom_sha":hashlib.sha256(rom).hexdigest(),"trace":[[hex(a),n,hex(b)] for a,n,b in s.trace],
            "known_gprs":{str(i):hex(v) for i,v in enumerate(s.reg) if v is not None},
            "gpio_boundary":s.gpio_boundary,
            "engine":"NOT_RUN","board_reset":"UNVERIFIED_EXTERNAL_HIGH_CANDIDATE"}

def verify_boundaries(rom):
    s=Strict(rom)
    def rejected(fn,expected):
        try:
            fn()
        except Stop as exc:
            assert exc.reason==expected,(exc.reason,expected)
        else:
            raise AssertionError("strict boundary unexpectedly permitted")
    rejected(lambda:s.read(0x002fc288,2),"UNMODELED_READ")
    rejected(lambda:s.write(0x0030c288,2,0),"UNMODELED_WRITE")
    rejected(lambda:s.write(BASE,4,0),"ROM_WRITE_REJECTED")
    rejected(lambda:s.read(RAM_LO,4),"UNINITIALIZED_SRAM")
    rejected(lambda:s.read(RAM_LO,4,fetch=True),"UNMODELED_FETCH")
    assert not s.ram and s.ram_writes==0
    print("PASS strict memory boundary negative checks")
    for source,initial in RESET_SCENARIOS.items():
        candidate=Strict(rom,source)
        assert candidate.read(RSR,2)==initial
        candidate.write(RSR,2,0)
        assert candidate.read(RSR,2)==initial
        candidate.write(RSR,2,7) # reserved bits cannot affect flags
        assert candidate.read(RSR,2)==initial
        candidate.write(RSR,2,0x8000)
        assert candidate.read(RSR,2)==(initial&0x7fff)
        candidate.write(RSR,2,0xffff)
        assert candidate.read(RSR,2)==0
        rejected(lambda:candidate.read(RSR,4),"UNMODELED_READ")
        rejected(lambda:candidate.read(0x00306100,2),"UNMODELED_READ")
    print("PASS conditional RSR W1C and unknown parallel-port boundary negative checks")

def verify_gpio_observation_interface():
    # This fixture is synthetic and never passed to Strict / stock ROM.
    # The same observe_halfword function handles the actual blocked read.
    component=MPIOSM()
    unknown=observe_halfword(component,MPIOSM_DR)
    assert unknown.report()=={"address":"0x306100","width":2,"known_mask":"0x0000",
                              "missing_mask":"0xffff","value":None}
    try:
        unknown.require_complete()
    except Unavailable:
        pass
    else:
        raise AssertionError("unknown GPIO unexpectedly supplied a word")
    component.observe_pads(KnownBits(0x8000,0x8001),component.observation_epoch)
    partial=observe_halfword(component,MPIOSM_DR)
    assert partial.report()["known_mask"]=="0x8001" and partial.report()["value"] is None
    try:
        partial.require_complete()
    except Unavailable:
        pass
    else:
        raise AssertionError("partial GPIO unexpectedly supplied a word")
    component.observe_pads(KnownBits(0x5aa5,0xffff),component.observation_epoch)
    complete=observe_halfword(component,MPIOSM_DR)
    assert complete.require_complete()==0x5aa5
    assert complete.report()["missing_mask"]=="0x0000"
    component.observe_pads(KnownBits(0,0xffff),component.observation_epoch)
    assert observe_halfword(component,MPIOSM_DR).require_complete()==0
    print("PASS shared GPIO observation interface: unknown/partial refused, explicit synthetic complete and sampled zero distinguished")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("rom",type=Path)
    parser.add_argument("--rsr-candidates",action="store_true",help="run explicit documented RSR histories, after unchanged strict-default acceptance")
    a=parser.parse_args()
    rom=a.rom.read_bytes()
    if len(rom)!=SIZE or hashlib.sha256(rom).hexdigest()!=SHA:
        raise SystemExit("REJECTED: not qualified 4570LM00 exact source")
    # 1MB is external-flash size; high vector + in-window absolute target
    # support a candidate only, not a measured reset configuration word.
    assert int.from_bytes(rom[0x100:0x104],"big")==0x4bf032ce
    assert unicorn.__version__=="2.1.4", "unqualified comparison core version"
    verify_boundaries(rom)
    verify_gpio_observation_interface()
    first=verified_run(rom,0x13579bdf)
    repeat=verified_run(rom,0xeac86420)
    assert first==repeat,"prefix depends on unconstrained initial values"
    assert a.rom.read_bytes()==rom,"input file changed"
    assert first["executed"]==30
    assert first["stop_pc"]=="0xfff03330" and first["reason"]=="UNMODELED_READ"
    assert first["detail"]=={"address":"0x2fc288","width":2}
    assert first["gpio_boundary"] is None
    assert (first["rom_reads"],first["sram_reads"],first["sram_writes"])==(1,1,6)
    # Retain known registers for repeat equality but do not publish ROM data.
    first["known_register_count"]=len(first.pop("known_gprs"))
    print(json.dumps(first,indent=2))
    print("PASS exact ROM, independent PPC instruction-state checks, two different poison initial states, unchanged ROM, stopped before unmapped or unsupported behavior")
    if a.rsr_candidates:
        for reset in RESET_SCENARIOS:
            result=verified_run(rom,0x13579bdf,reset)
            assert result==verified_run(rom,0xeac86420,reset)
            assert a.rom.read_bytes()==rom
            assert result["executed"]==42 and result["reason"]=="UNMODELED_READ"
            assert result["stop_pc"]=="0xfff03360" and result["detail"]=={"address":"0x306100","width":2}
            assert (result["rom_reads"],result["sram_reads"],result["sram_writes"])==(1,1,7)
            assert result["rsr_reads"]==1 and result["rsr_writes"]==1 and result["rsr_final"]==0
            assert result["rsr_saved"]==RESET_SCENARIOS[reset]
            assert result["gpio_boundary"]=={
                "address":"0x306100","width":2,"known_mask":"0x0000",
                "missing_mask":"0xffff","value":None,
                "status":"BOARD_PAD_OBSERVATION_UNAVAILABLE",
                "model":"CONDITIONAL_RESET_COMPONENT",
                "direction_candidate":0,"pinmux_candidate":0,
                "silicon":"UNKNOWN","native_response_supplied":False,
            }
            result["known_register_count"]=len(result.pop("known_gprs"))
            print(json.dumps(result,indent=2))
            print("PASS conditional "+reset+" exact RSR model and next boundary")

if __name__=="__main__":
    main()
