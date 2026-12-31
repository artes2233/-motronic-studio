#!/usr/bin/env python3
"""Влияние карт: каждую меняем на +20 и -20 % в ОЗУ и сравниваем с тем же прогоном без правки.
Запуск: влияние_карт.py <vm> <mask.bin> <патч.bin> <карты.json> <часть> <всего частей> [--b20]"""
import json,re,subprocess,sys
V,M,P,J,k,n=sys.argv[1:7]; ex=['--b20'] if '--b20' in sys.argv else []
maps=json.load(open(J)); img=open(P,'rb').read()
def run(edit,cold,phase=0):
    p=subprocess.Popen([V,'--rom',P,'--mask',M]+ex,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    def c(x): p.stdin.write(x+'\n');p.stdin.flush();return p.stdout.readline().strip()
    c('SET_FAULT lambda 1'); c(f'SET_COOLANT {0 if cold else 82}'); c(f'RUN_SLOTS {25+phase}')
    def poke():
        if edit: c(f'POKE {edit[0]:x} {edit[1].hex()}')
    if cold: poke()
    c('PROBE 1'); c('START_ENGINE'); o=[]; reads=0
    if cold: S=[('пуск',0,0,30),('после пуска',0,0,60)]
    else:
        c(f'RUN_SLOTS {180+phase*3%7}'); poke(); S=[('ХХ',0,0,100),('частичная',15,50,100),('средняя',40,120,100),('полный газ',100,200,100)]
    for nm,pd,ld,w in S:
        c(f'SET_PEDAL {pd}'); c(f'SET_LOAD {ld}'); c(f'RUN_SLOTS {w}'); q=[]
        for _ in range(8): q.append(dict(re.findall(r'(\w+)=(\S+)',c('RUN_SLOTS 2'))))
        o.append((nm,{z:sum(float(r[z]) if r[z]!='nan' else 0 for r in q)/8 for z in('rpm','ecu_fuel_word','ecu_load_ms','ign','lambda_afr','iac')},int(q[-1]['resets'])+int(q[-1]['wd_resets'])))
    if edit: reads=len(c(f'PROBED r {edit[0]:x} {edit[0]+len(edit[1]):x}').split())-1
    c('BYE'); p.wait(); return o,reads
NAME={'rpm':'обороты','ecu_fuel_word':'впрыск','ecu_load_ms':'нагрузка','ign':'угол','iac':'клапан ХХ'}
TOL={'rpm':.03,'ecu_fuel_word':.025,'ecu_load_ms':.025,'ign':.8,'iac':.04}
# собственный разброс модели: восемь прогонов без правки с разным моментом пуска; эффект карты считается только за его пределами
many={c:[run(None,c,f)[0] for f in range(8)] for c in(0,1)}
base={c:[(p[0],{z:(min(r[i][1][z] for r in many[c]),max(r[i][1][z] for r in many[c])) for z in TOL},max(r[i][2] for r in many[c])) for i,p in enumerate(many[c][0])] for c in(0,1)}
if k=='0': print(json.dumps(base,ensure_ascii=False),file=sys.stderr)
only=[int(x) for x in sys.argv[-1][3:].split(',')] if sys.argv[-1].startswith('id=') else None
for m in [x for x in maps if x['id'] in only] if only else maps[int(k)::int(n)]:
    a=int(m['адрес_ПЗУ'],16); d=img[a-0x8000:a-0x8000+m['байт']]; best={0:(0,''),1:(0,'')}; stall=[]; rd=0
    for sgn in(1.2,.8):
        if m.get('слово'): e=b''.join(min(65535,max(0,round((d[i]|d[i+1]<<8)*sgn))).to_bytes(2,'little') for i in range(0,len(d),2))
        else: e=bytes(min(255,max(0,round(v*sgn))) if round(v*sgn)!=v else min(255,max(0,v+(1 if sgn>1 else -1))) for v in d)
        for c in(0,1):
            o,r=run((a-0x9A00,e),c); rd=max(rd,r)
            for (nm,x,rs),(_,y,rs0) in zip(o,base[c]):
                if rs>rs0 or (x['rpm']<300<y['rpm'][0]): stall.append('+20 %' if sgn>1 else '−20 %')
                for z in TOL:
                    near=min(y[z][1],max(y[z][0],x[z])); dv=abs(x[z]-near)/(1 if z=='ign' else max(1e-6,abs(near)))/TOL[z]/(6 if nm=='полный газ' and z in('ecu_fuel_word','ecu_load_ms') else 3 if nm=='полный газ' and z=='ign' else 1)  # у отсечки впрыск и угол скачут сами
                    if dv>best[c][0]: best[c]=(dv,f"{nm}: {NAME[z]} {near:.4g} → {x[z]:.4g} ({'+' if sgn>1 else '−'}20 %)")
    m['читалось_байт']=rd; m['онлайн']='на ходу' if best[0][0]>1 else 'эффект при правке до пуска' if best[1][0]>1 else 'читается, явного эффекта в прогонах нет' if rd else 'в прогонах не читалась'
    m['самый_заметный_эффект']=best[0][1] if best[0][0]>1 else best[1][1] if best[1][0]>1 else ''
    m['мотор_глох_или_сбрасывался']='; '.join(sorted(set(stall))); print(json.dumps(m,ensure_ascii=False),flush=True)
