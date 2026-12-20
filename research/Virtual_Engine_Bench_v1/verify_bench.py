#!/usr/bin/env python3
'''Independent acceptance for known 2000→3200 stock VM runs and optional ADC0 step.'''
from pathlib import Path
import collections,csv,hashlib,json,sys
def rows(p,f): 
 with (p/f).open() as file:yield from csv.DictReader(file,delimiter=';')
def verify(p,nom):
 z=json.loads((p/'run.json').read_text());c=z['config'];end=c['duration_model_cycles']
 assert c['rpm_nominal']==nom and z['status']=='complete' and z['native_exit_code']==0 and not z['mux_enabled']
 s=z['summary']
 raw_frames=[]
 for k in ('resets=0','watchdog=0','HSI_lost=0','HSO_overwrite=0','overruns=0','collisions=0','ROM_check=PASS'):
  assert k in s,(k,s)
 assert hashlib.sha256((p/'scenario.csv').read_bytes()).hexdigest()==z['scenario_sha256']
 h=4_000_000//nom;assert nom*h==4_000_000
 tape=[line.split(';') for line in (p/'scenario.csv').read_text().splitlines()]
 edges=[(int(t),int(v)) for t,k,i,v in tape if k=='HSI']
 assert all((k!='HSI' or i=='1') and 0<=int(t)<end for t,k,i,v in tape)
 want=[]
 for rev in range((end-120000+120*h-1)//(120*h)):
  want.extend((120000+(rev*120+k)*h,k%2) for k in range(1,117) if 120000+(rev*120+k)*h<end)
 assert want==edges and edges[116][0]-edges[115][0]==5*h
 assert edges[116][0]-edges[114][0]==6*h
 p23=[(int(t),int(v)) for t,k,i,v in tape if k=='P23']
 assert (p23[0]==(0,1) and p23[1]==(120000+123*h,0) and p23[2]==(125000+123*h,1))
 exp=nom*4
 speed=[r for r in rows(p,'speed.csv') if r['pc']=='e05b' and int(r['cycle'])>=14_000_000]
 assert len(speed)>5 and set(int(r['word4472_raw']) for r in speed)=={exp},collections.Counter(r['word4472_raw'] for r in speed)
 times=[int(r['cycle']) for r in speed]
 gaps=[j-i for i,j in zip(times,times[1:])]
 assert all(abs(gap-40*h)<=200 for gap in gaps)
 trace=[r for r in rows(p,'trace.csv') if int(r['cycles'])>=14_000_000]
 assert trace and set(int(r['4472']) for r in trace)=={exp}
 assert set(int(r['CD']) for r in trace)=={min(255,exp//160)}
 adc0=[r for r in rows(p,'adc_conversions.csv') if int(r['command'])&7==0]
 assert adc0 and {int(r['raw10']) for r in adc0}=={c['adc_raw10'][0],*[x['raw10'] for x in c['steps'] if x['adc_channel']==0]}
 frames=[r for r in rows(p,'exchange.csv') if r['length']=='5']
 assert frames
 for f in frames:
  b=bytes.fromhex(f['data_hex']);assert len(b)==5 and int(f['word_le_raw'])==int.from_bytes(b[-2:],'little')
 assert len(list(rows(p,'exchange.csv')))==len(frames)+1
 m=[r for r in rows(p,'maps.csv') if r['kind']=='table_read_f8c4']
 assert m and all(r['table_ptr']=='f8c4' for r in m)
 print(p.name, 'HSI1',len(edges), 'model speed samples',len(speed),'4472',exp,'CD',exp//160,
       'speed period range',min(gaps),max(gaps),'ADC0',sorted({int(r['raw10']) for r in adc0}),'F8C4 maps',len(m),'board frames',len(frames),
       'last_board_raw',frames[-1]['word_le_raw'],'last_ADC0_LUT_RAW',trace[-1]['457C'])
 return z
a,b=(Path(k) for k in sys.argv[1:3])
za,zb=verify(a,2000),verify(b,3200)
assert dict(za['config'],rpm_nominal=3200)==zb['config']
if len(sys.argv)>=4:
 adc=Path(sys.argv[3]);zc=verify(adc,2000)
 assert dict(za['config'],steps=zc['config']['steps'])==zc['config']
 assert zc['config']['steps']==[{'cycle':18000000,'adc_channel':0,'raw10':777}]
 assert za['last_modeled_five_byte_packet']['word_le_raw']!=zc['last_modeled_five_byte_packet']['word_le_raw']
 for f,tlabel in [('trace.csv','cycles'),('exchange.csv','ack_cycle'),('speed.csv','cycle'),
                  ('adc_conversions.csv','cycle'),('maps.csv','cycle'),('diagnostics.csv','cycle')]:
  def prior(p):return [r for r in rows(p,f) if int(r[tlabel])<18000000]
  x,y=prior(a),prior(adc);assert x==y and x
  print('Exact before ADC0 step',f,len(x))
 rom=Path(sys.argv[4] if len(sys.argv)>4 else 'stock25/b25/7951.bin').read_bytes()
 assert hashlib.sha256(rom).hexdigest()=='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
 def maf(k):
  j=0x6bfc+2*(k>>2);return int.from_bytes(rom[j:j+2],'little')
 assert (maf(400),maf(777))==(409,1665)
 adc0=next(r for r in rows(adc,'adc_conversions.csv') if int(r['command'])&7==0 and r['raw10']=='777')
 hold=next(r for r in rows(adc,'trace.csv') if int(r['cycles'])>int(adc0['cycle']) and int(r['457C'])==maf(777))
 assert int(adc0['cycle'])==18007430 and int(hold['cycles'])==18536740
 tail=list(rows(adc,'trace.csv'))[-1]
 assert int(tail['457C'])==maf(777) and (int(tail['4006'])&4) and int(tail['R8C'])==int(tail['44CC'])==544
 print('ADC0 first converted 777 at',adc0['cycle'],'457C plateau',hold['457C'],'at',hold['cycles'],
       'later fallback flag set; effective RAW R8C',tail['R8C'])
print('PASS paired virtual input bench; no physical RPM, volts, injector milliseconds, or K-line claim')

