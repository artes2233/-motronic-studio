"""Read bytes and decode known dispatch/CO job instructions. Never execute PRG or ECU operations."""
import json,sys,pathlib,hashlib,struct
from best1_reader import extract,dcode

def u16(data,off):return int.from_bytes(data[off:off+2],'little')
def rel16(data,pc,base,opcode):
    i=pc-base
    assert data[i]==opcode,(hex(pc),hex(data[i]))
    return (pc+3+int.from_bytes(data[i+1:i+3],'little',signed=True))&0xffff
def match(data,pc,base,h):
    z=bytes.fromhex(h);i=pc-base
    assert data[i:i+len(z)]==z,(hex(pc),h)
    return z.hex()
def hx(n):return f'{n:04X}'
def audit(mask,rom):
    mask_sites={}
    for pc in range(0x2580,0x26b0):
        i=pc-0x2000
        if mask[i:i+2]==b'\x9b\x01' and mask[i+3:i+5]==b'\x80\x26':
            slot=0x8000+mask[i+2]
            mask_sites.setdefault(hx(slot),[]).append({'pc':hx(pc),'command':f'{rom[slot-0x8000]:02X}'})
    m=[(0x2588,0x8023),(0x25f3,0x8026)]
    assert [rel16(mask,a,0x2000,0xef) for a,_ in m]==[b for _,b in m]
    assert rel16(rom,0x8023,0x8000,0xe7)==0xb8a2
    assert rel16(rom,0x8026,0x8000,0xe7)==0xb8c5
    for pc,offset,cmd in [(0xb8c5,0x8075,0x21),(0xb8d1,0x8076,0x22),(0xb934,0x8077,0x23)]:
        assert rom[offset-0x8000]==cmd
        match(rom,pc,0x8000,f'9b01{offset&255:02x}8026')
    seq={
        'DTC_or_report_09_hook':[(0xb8a2,'9908e2d71d'),(0xb8aa,'9b01b7461c'),(0xb8b6,'171c'),(0xb8b8,'c701b7461c'),(0xb8bf,'b103e2')],
        'CO_state_and_gates':[(0xb8cc,'b10be2'),(0xb8d8,'c3019e4100'),(0xb8dd,'c301a24100'),(0xb8e2,'31b64a'),(0xb912,'c4ca1c'),(0xb919,'c3019e411c'),(0xb922,'c301a2411c'),(0xb927,'9108c7'),(0xb93b,'8b01724400'),(0xb942,'b369f8001c'),(0xb947,'3a1ce5'),(0xb94a,'b10ce2')],
        'CO_read_response':[(0xb9d0,'b30184801c'),(0xb9d5,'c70196461c')],
    }
    checked={k:[(hx(pc),match(rom,pc,0x8000,h)) for pc,h in vs] for k,vs in seq.items()}
    assert rom[0x84]==0xeb
    branches={hx(pc):hx(rel16(rom,pc,0x8000,0xe7)) for pc in (0xb951,0xb95a,0xb962,0xb9e2)}
    assert branches=={'B951':'26B5','B95A':'B97E','B962':'B9E5','B9E2':'2E98'}
    return {'mask_compare_sites':mask_sites,'mask_to_stock_external':[(hx(a),hx(b)) for a,b in m],
            'co_branch_targets':branches,'checked_bytes':checked,'co_get_response_type':'EB'}
def prg_inspect(path):
    q=path.read_bytes(); b,j=extract(path)
    end_of_code=struct.unpack_from('<I',q,0x78)[0]
    result={}
    for job,pc in j.items():
        if not job.startswith('CO_ABGLEICH_'):continue
        end=min(k for k in [*j.values(),end_of_code] if k>pc)
        inst=list(dcode(b,pc,end))
        sends=[(hx(a),args[1].hex() if isinstance(args[1],bytes) else 'constructed buffer') for a,op,args,_ in inst if op=='xsend']
        init=[hx(a) for a,op,args,_ in inst if op=='move' and isinstance(args[1],bytes) and args[1][:3]==b'\x06\x00\x22']
        if job.endswith('LESEN'): assert [x[1][:6] for x in sends]==['040021']
        elif job.endswith('VERSTELLEN'):assert [x[1] for x in sends]==['04002101','constructed buffer'] and len(init)==1
        elif job.endswith('PROGRAMMIEREN'):assert [x[1][:6] for x in sends]==['040023']
        result[job]={'entry':hx(pc),'send_instructions':sends,'constructed_cmd22_template_at':init,
                     'result_keys':[args[0].decode('ascii').strip('\0') for _,m,args,_ in inst if m in ('ergi','ergs') and isinstance(args[0],bytes)]}
    assert len(result)==3
    return {'file':path.name,'sha256':hashlib.sha256(q).hexdigest(),'jobs':result}
root=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else '.')
paths=('stock25/b20/7951.bin','stock25/b25/7951.bin','temp_audit/7951.bin')
mask=(root/'temp_audit/mask.bin').read_bytes()
assert len(mask)==8192
results={}
for path in paths:
    rom=(root/path).read_bytes();assert len(rom)==32768
    results[path]=audit(mask,rom)
assert len({json.dumps(v,sort_keys=True) for v in results.values()})==1
print(json.dumps({'identical_stock':list(results),'static':next(iter(results.values())),
 'diolum':[prg_inspect(root/'diolum_dme31'/x) for x in ('DME31.prg','DME31_R.prg')]},indent=2))
