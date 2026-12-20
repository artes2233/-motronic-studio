"""Inspect only nine named scales in the pinned DME31 job directory/table bytes; no PRG execution."""
from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
import struct

PRG_SHA='e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b'
ROWS=(
 ('STATUS_MOTORDREHZAHL','Motordrehzahl','U8_FIRST','1','40','0','1/min',None),
 ('STATUS_MOTORTEMPERATUR','Motortemperatur','U16_BE','2','T_NTC','0','Grad C','MUX1'),
 ('STATUS_AN_LUFTTEMPERATUR','Ansauglufttemp','U16_BE','2','T_NTC','0','Grad C','MUX0'),
 ('STATUS_LMM_VOLT','LMM_V','U16_BE','1','0.003175','1.899','V','ADC0'),
 ('STATUS_DKP_VOLT','DKP_V','U16_BE','1','0.005','0','V','ADC2'),
 ('STATUS_UBATT','Ubatt','U16_BE','1','0.017025','0','V','ADC3'),
 ('STATUS_ZUENDWINKEL','ZW','U8_FIRST','1','-0.75','78','Grad KW',None),
 ('STATUS_L_SONDE','L_Sonde','U16_BE','1','0.00125','0','V','ADC6'),
 ('STATUS_GESCHWINDIGKEIT','Geschwindigkeit','U8_FIRST','1','1.156','0','km/h',None),
)
SPEC={r[0]:r[1:] for r in ROWS}
MATRIX_FIELDS=['NAME','QUELLE','ZELLE','ORD','TYP','FAKT_A','FAKT_B','EINH']
def need(ok,code):
    if not ok:raise ValueError(code)

def work(b,j0,proof_row):
    """Bounded static proof of the branch selected by this exact matrix TYP."""
    tokens=[]; j=j0
    for _ in range(155):
        pos=j; op, modes=b[j:j+2]; j+=2; args=[]
        for n in (modes>>4,modes&15):
            length=(0,1,1,1,1,1,2,4,0,3,2,4,5,4,4,3)[n]
            if n==8:
                length=int.from_bytes(b[j:j+2],'little');j+=2;need(length<=100,'NAMED_PRG_STRING_BOUND')
            val=b[j:j+length]; j+=length; args.append(val)
        tokens.append((pos,op,args))
        if op==29:break
    need(tokens[-1][1]==29,'NAMED_JOB_STATIC_EOJ')
    find=lambda op,token:[i for i,o,z in tokens if o==op and token in z]
    for s in (b'ORD\0', b'TYP\0', b'EINH\0'):
        need(len(find(0x7d,s))==1,'NAMED_JOB_FORMAT_CONTROL')
    pa=find(0x7d,b'FAKT_A\0');pb=find(0x7d,b'FAKT_B\0')
    mul=[i for i,o,_ in tokens if o==0x3d]; add=[i for i,o,_ in tokens if o==0x3b]
    # Numeric transform and table-transform occur in each job; the data table selects TYP.
    lookup=find(0x7c,b'WERT\0');lookup_out=find(0x7d,b'ERGEBNIS\0')
    table_select=find(0x7b,b'BetriebswMatrix\0')
    need(len(pa)==2 and len(pb)==len(mul)==len(add)==1 and pa[0]<mul[0]<pb[0]<add[0]<pa[1],'NAMED_SCALE_REAL_OP_SEQUENCE')
    need(len(table_select)==1 and len(lookup)==len(lookup_out)==1 and pa[1]<lookup[0]<lookup_out[0],'NAMED_NTC_REAL_TABLE_SEQUENCE')
    need(find(0x7c,b'NAME\0') and find(0x00,proof_row.encode()+b'\0'),'NAMED_JOB_ROW_LOOKUP')
    return {'entry_offset':j0,'table_by_name':table_select[0],'raw_order':find(0x7d,b'ORD\0')[0],
            'typ_branch':find(0x7d,b'TYP\0')[0], 'unit_field':find(0x7d,b'EINH\0')[0],
            'linear_sites':{'A':pa[0],'multiply':mul[0],'B':pb[0],'add':add[0]},
            'lookup_sites':{'table':pa[1],'key':lookup[0],'result':lookup_out[0]}}

@dataclass
class ModelScale:
    maps:dict; table:list; evidence:dict
    def convert(self,job,payload):
        name,raw_layout,typ,a,b,unit,_=SPEC[job];need(len(payload)==2,'NAMED_REPLY_EXPECTS_TWO')
        raw=payload[0] if raw_layout=='U8_FIRST' else int.from_bytes(payload,'big')
        need(raw_layout=='U8_FIRST' or raw<=1023,'NAMED_ADC_RAW10_RANGE')
        y=Decimal(raw)*Decimal(a)+Decimal(b) if typ=='1' else Decimal(self.table[raw])
        return raw,format(y,'f'),unit

def load(data,normal):
    need(sha256(data).hexdigest()==PRG_SHA and normal['sha256']==PRG_SHA,'EXACT_DME31_PRG')
    b=data[:160]+bytes(v^247 for v in data[160:]); u=lambda p:struct.unpack_from('<I',b,p)[0]
    p=u(0x88);count=struct.unpack_from("<I",data,p)[0];need(count==34,'DIRECTORY_SIZE')
    jobs={b[j:j+64].split(b'\0',1)[0].decode('ascii'):u(j+64) for j in range(p+4,p+4+count*68,68)}
    need(len(jobs)==34,'DIRECTORY_DUPLICATE')
    p=u(0x84);ts={}
    for j in range(p+4,p+4+u(p)*80,80):
        nm=b[j:j+64].split(b'\0',1)[0].decode('ascii')
        if nm not in ('BETRIEBSWMATRIX','T_NTC'):continue
        off,zero,cols,n=struct.unpack_from('<4I',b,j+64);need(zero==0 and 0<cols<=8 and 0<n<=3100,'TABLE_LIMITS')
        values=[];at=off
        for _ in range(n+1):
            row=[]
            for _ in range(cols):
                end=b.index(0,at); need(end-at<=40,'TABLE_STRING_LIMIT')
                row.append(b[at:end].decode('ascii')); at=end+1
            values.append(row)
        ts[nm]=(off,values)
    off,m=ts['BETRIEBSWMATRIX'];need(m[0]==MATRIX_FIELDS,'MATRIX_HEADER_AND_FIELDS')
    matrix={r[0]:dict(zip(m[0],r)) for r in m[1:]}
    need(normal['matrix']==matrix,'MATCH_ALL_MATRIX_SOURCE_BYTES')
    ntc_off,t=ts['T_NTC'];need(t[0]==['WERT','ERGEBNIS'],'NTC_NAMES')
    vals={};duplicates={}
    for r,v in t[1:]:
        if r=='0xXYZW':need(v=='-999','NTC_SENTINEL');continue
        idx=int(r,16)
        need(0<=idx<1024 and (idx not in vals or vals[idx]==int(v)),'NTC_ALIASES')
        vals[idx]=int(v);duplicates[idx]=duplicates.get(idx,0)+1
    table=[vals[i] for i in range(1024)];need(table==normal['ntc'] and set(duplicates.values())=={3},'MATCH_ALL_1024_SOURCE_NTC_ENTRIES')
    evidence={'prg_sha256':PRG_SHA,'scope':'STATIC_NORMAL_DME31_DISPLAY_SCALE; PRG_RUNTIME_NOT_EXECUTED',
              'matrix_offset':off,'ntc_offset':ntc_off,'ntc_values':len(table),'jobs':{}}
    for j,n,raw,typ,a,d,u,inp in ROWS:
        e=matrix[n];need((typ,a,d,u)==tuple(e[k] for k in ('TYP','FAKT_A','FAKT_B','EINH')),'EXACT_NAMED_PARAMS')
        need(e['ORD']==('HL' if raw=='U16_BE' else '--'),'EXACT_BYTE_ORDER')
        need((e['QUELLE']=='ADC')==bool(inp),'EXACT_SOURCE_CLASS')
        evidence['jobs'][j]={'row':e,'raw_layout':raw,'native_signal':inp,**work(b,jobs[j],n)}
    return ModelScale(matrix,table,evidence)
