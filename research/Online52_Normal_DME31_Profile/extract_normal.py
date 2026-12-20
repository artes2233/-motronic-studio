"""Read normal DME31 PRG as data. Refuse Ratio PRG and inconsistent aliases."""
import pathlib,struct,sys,json,hashlib
PIN='e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b'
q=pathlib.Path(sys.argv[1]).read_bytes()
assert hashlib.sha256(q).hexdigest()==PIN,'expected normal DME31 PRG from DIOLUM'
b=q[:160]+bytes(x^247 for x in q[160:])
def integer(off):return struct.unpack_from('<I',b,off)[0]
def cstr(x):return x.split(b'\0')[0].decode('ascii')
t=integer(0x84)
tables={}
for i in range(integer(t)):
 o=t+4+80*i;n=cstr(b[o:o+64]);p,zero,cols,nrows=struct.unpack_from('<IIII',b,o+64)
 assert zero==0 and p<len(b)
 entries=b[p:].split(b'\0',cols*(nrows+1))[:-1]
 assert len(entries)==cols*(nrows+1)
 keys=[cstr(x) for x in entries[:cols]]
 if n in ('BETRIEBSWMATRIX','BITS','T_NTC'):
  tables[n]=([dict(zip(keys,[cstr(x) for x in entries[j:j+cols]])) for j in range(cols,len(entries),cols)],p)
m={r['NAME']:r for r in tables['BETRIEBSWMATRIX'][0]}
assert [(m[k]['ZELLE'],m[k]['ORD']) for k in ('ZW','DKP_V','Motortemperatur','Ansauglufttemp','Ubatt','Geschwindigkeit')]==[
 ('0x00AE','--'),('0x02','HL'),('0x08','HL'),('0x07','HL'),('0x03','HL'),('0x0842','--')]
assert [(m[k]['FAKT_A'],m[k]['FAKT_B']) for k in ('ZW','DKP_V','Ubatt','Geschwindigkeit')]==[
 ('-0.75','78'),('0.005','0'),('0.017025','0'),('1.156','0')]
ntc={};aliases={}
for x in tables['T_NTC'][0]:
 k=x['WERT']; v=int(x['ERGEBNIS'])
 if k=='0xXYZW':
  assert v== -999;continue
 a=int(k,16)
 assert 0<=a<=1023 and (a not in ntc or ntc[a]==v)
 ntc[a]=v;aliases[a]=aliases.get(a,0)+1
assert set(aliases)==set(range(1024)) and set(aliases.values())=={3}
flags=tables['BITS'][0];assert len(flags)==7
j=integer(0x88);jobcount=struct.unpack_from('<I',q,j)[0]
jobs={cstr(b[j+4+i*68:j+4+i*68+64]):integer(j+4+i*68+64) for i in range(jobcount)}
assert jobs['STATUS_DIGITAL']==0x7d33
digital_sites={'00B6':0x7d57,'009E':0x7eac,'08CF':0x7fce}
for a,pc in digital_sites.items():
 assert b[pc:pc+11]==bytes([0x2a,0x18,0x1e,6,0,6,0,1,1])+bytes.fromhex(a), (a,pc)
mask=pathlib.Path(sys.argv[2]).read_bytes()
assert mask[0xca4:0xcb9]==bytes.fromhex('65003e1e8900401ed31189ff5f1edb0bb21f1dc67b')
print(json.dumps({'sha256':PIN,'matrix':m,'bits':flags,'ntc':[ntc[a] for a in range(1024)],
 'ntc_alias_rows':sum(aliases.values()),'ntc_sentinel':-999,'digital_01_xsend':digital_sites,
 'logical_address_translation':{'pc':'2CA4','add':'3E00','0842':'4642','08CF':'46CF'},
 'table_offsets':{k:v[1] for k,v in tables.items()},
 'relevant_job_offsets':{k:jobs[k] for k in ('STATUS_ZUENDWINKEL','STATUS_DKP_VOLT','STATUS_MOTORTEMPERATUR','STATUS_AN_LUFTTEMPERATUR','STATUS_UBATT','STATUS_GESCHWINDIGKEIT','STATUS_DIGITAL')}},indent=2,ensure_ascii=False))
