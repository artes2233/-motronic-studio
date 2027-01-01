"""Read-only BMS46 nominal clock inference, NOT a board clock profile.
No ROM execution, transmission, writes or authorization. Validate pinned ROMs,
ordinary SCI configuration evidence and the clock relationships, but never mark
a board qualified from a match to a nominal diagnostic bitrate.
"""
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import sys

HASHES = {
    "Q28G": "d3c3abb5236240906a9d8851b31802e0751c233ebe0bba58d2c51f66e137679d",
    "P2AG": "2541f71429e235e4b66ec9908477aafa0ee19f4151eb7c0bdcb7bc759aca11f2",
    "P2FG": "4291baa72a5000e4f0aff12609f5ab97174554368b12ff4901608c236a4582d1",
    "O2AG": "5ea5aab612fd8ec0f622ef6e94d34dfd1a46647fe691df260aebf8ae40e3ef80",
}
# NXP MC68336/376 UM §5.3.2, §9.5.3 and D.6. No unknown inputs supplied.
def sci_baud(fsys:int, divisor:int)->Fraction:
    assert isinstance(fsys,int) and fsys>0
    assert 1<=divisor<=8191
    return Fraction(fsys,32*divisor)
def pll_multiplier(syncr:int)->Fraction:
    assert 0<=syncr<=0xffff
    w=(syncr>>15)&1
    x=(syncr>>14)&1
    y=(syncr>>8)&63
    # NXP §5.3.2 formula. Here only W=0 actual and reset cases.
    assert w==0, "other W configurations not qualified by this restricted audit"
    return Fraction((y+1)*(2**x),32)

def verify_blob(blob:bytes,id:str)->dict:
    assert len(blob)==262144 and sha256(blob).hexdigest()==HASHES[id], "unqualified ROM"
    assert blob[0x40e:0x416]==bytes.fromhex("33 fc 7f 00 00 ff fa 04")
    assert blob[0x137e:0x1386]==bytes.fromhex("33 fc 00 34 00 ff 83 9c")
    assert blob[0x17c0:0x17c8]==bytes.fromhex("33 f9 00 ff 83 9c 00 ff")
    assert blob[0x17c8:0x17ca]==bytes.fromhex("fc 08") # SCCR0 target
    assert blob[0x33f8:0x3400]==bytes.fromhex("33 fc 00 34 00 ff fc 08")
    assert blob[0x1ecc:0x1eda]==bytes.fromhex("20 7c 00 00 3f 36 33 f0 12 00 00 ff 83 9c")
    divisors=tuple(int.from_bytes(blob[i:i+2],"big") for i in range(0x3f36,0x3f42,2))
    assert divisors==(52,26,13,10,5,4)
    return {"clock_request":0x7f00,"default_divisor":52,"table_contains_four":True,
            "nominal_system_clock_inference":"16MHz", "board_clock_verified":False,
            "modclk":"UNKNOWN","lock":"UNKNOWN","engine":"NOT_RUN"}

def tests():
    assert pll_multiplier(0x3f00)==2
    assert pll_multiplier(0x7f00)==4
    assert sci_baud(16_000_000,52)==Fraction(125_000,13)
    assert abs(sci_baud(16_000_000,52)-9600)<16
    assert sci_baud(16_000_000,4)==125_000
    assert sci_baud(4_194_000*4,52)>10_080
    assert abs(sci_baud(4_194_000*4,52)/9600-1)>Fraction(5,100)
    # PLL reference 4MHz and direct external 16MHz predict the same serial rate.
    assert 4_000_000*pll_multiplier(0x7f00)==16_000_000
    try:
        verify_blob(bytes(262144),"Q28G")
    except AssertionError:
        pass
    else:
        raise AssertionError("unqualified ROM must not pass")
    print("PASS rational clock relationships and unqualified ROM rejection")

def main(root:Path):
    tests()
    for id in HASHES:
        p=root/f"01119700F000{id}.bin"
        original=p.read_bytes()
        evidence=verify_blob(original,id)
        print(f"{id}: {evidence}")
        assert p.read_bytes()==original
    print("RESULT 4 exact ROM signatures; nominal clock inferred, PCB strap/lock UNVERIFIED; no CPU execution")

if __name__=="__main__":
    main(Path(sys.argv[1]))
