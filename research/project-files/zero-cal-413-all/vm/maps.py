"""Список карт: T=A|U python3 maps.py <файл без расширения>. Нужны готовые scan_<T>_*.json."""
import csv,glob,json,sys
from scan import *
X='описания M3';M='описания M3, подтверждено в модели';K='код'
# номера кода 0701; в коде 0200 всё после 0084 сдвинуто на 2
NAMES={0x04:('Топливо на прокрутке стартером',X),0x06:('Датчик антифриза, перевод в температуру',M),
 0x08:('VANOS выключен: время привода, частичный газ',X),0x0A:('VANOS включён: время привода, частичный газ',X),
 0x0C:('VANOS выключен: время привода, полный газ',X),0x0E:('VANOS включён: время привода, полный газ',X),
 0x18:('VANOS: порог нагрузки включения',X),0x1A:('VANOS: порог нагрузки выключения',X),0x1C:('VANOS: добавка к порогу нагрузки от температуры',K),
 0x1E:('VANOS: порог дросселя',K),0x20:('VANOS: порог дросселя',K),0x22:('VANOS: задержка переключения',K),
 0x28:('Задержка форсунок от напряжения',X),0x2A:('Обогащение при ускорении',X),0x34:('Поправка впрыска',X),
 0x46:('Обогащение от температуры, P/N',X),0x48:('Обогащение от температуры, D/R',X),0x5C:('Топливо на холостом',X),
 0x5E:('Топливо, полный газ, VANOS выключен',M),0x60:('Топливо, полный газ, VANOS включён',X),
 0x62:('Топливо, частичный газ, VANOS выключен',M),0x64:('Топливо, частичный газ, VANOS включён',M),
 0x92:('Поправка угла от температуры мотора',X),0x9A:('Угол, полный газ, VANOS выключен',M),0x9C:('Угол, полный газ, VANOS включён',X),
 0xA8:('Угол, частичный газ, VANOS выключен',M),0xAA:('Угол, частичный газ, VANOS включён',M),0xB4:('Время накопления катушек',M),0xBA:('Клапан адсорбера',X),
 0xF0:('Обороты холостого хода, АКПП',X),0xF2:('Обороты холостого хода, основные',X),0xF4:('Обороты холостого хода, кондиционер',X),0xF6:('Обороты холостого хода, вариант',X)}
UNIT={**{k:('угол = (значение - 60) x 0,75°') for k in(0x92,0x9A,0x9C,0xA8,0xAA)},**{k:'смесь = 14,7 x 128 / значение' for k in(0x5C,0x5E,0x60,0x62,0x64)},**{k:'x10 об/мин' for k in(0xF0,0xF2,0xF4,0xF6)}}
AX={0xD0:('обороты, об/мин',40),0xD5:('нагрузка, мс',.05),0xD7:('антифриз, °C примерно',None),0xD3:('воздух, °C примерно',None),0xCC:('дроссель, %',.392),0xD8:('напряжение, В',.0681)}
def ax(p):
    n=ROM[p+1];v=256;b=[]
    for d in reversed(ROM[p+2:p+2+n]): v-=d;b.insert(0,v)
    return ROM[p],n,b
def show(a):
    nm,k=AX.get(a[0],(f'ячейка {a[0]:02X}, сырое',1))
    return nm,' '.join(f'{x*.75-48:.0f}' if k is None else f'{round(x*k,2):g}' for x in a[2])
res={}
for f in glob.glob(f'{H}/scan_{T}_?.json'): res.update({int(a):b for a,b in json.load(open(f)).items()})
assert len(res)==len(L)
def text(r):
    if not r['use']: return 'не читалась'
    best={}
    for k,md,rpm,a,b in r['effect']:
        if k=='накопление' and (b==0 or abs(b/a-1)<.3): continue   # меньшее модель меряет неточно
        s=(b/a-1)*100 if k in('впрыск','накопление') and a else b-a
        if k not in best or abs(s)>abs(best[k][0]): best[k]=(s,md,rpm)
    u={'впрыск':' %','накопление':' %','угол':'°'}
    return '; '.join(f'{k} {-s if k=="угол" else s:+.1f}{u.get(k,"")} ({md}{f", {r_}" if r_ else ""})' for k,(s,md,r_) in best.items()) or 'не замечено'
rows=[];J=[]
for o,p in L:
    k=o-2 if M3 and o>0x86 else o;sz,ty,h=info(o,p);xs=ax(p) if ty in('1D','2D','ось') else None;ys=ax(p+2+xs[1]) if ty=='2D' else None
    nm=('Отсечка: обороты в зависимости от скорости',M3 and X) if M3 and o==0x86 else NAMES.get(k,('',''))
    un='x40 об/мин' if M3 and o==0x86 else UNIT.get(k,'')
    seen={r[0] for r in res[o]['effect']}&({'впрыск'} if k in(0x5E,0x60,0x62,0x64) else {'угол'} if k in(0x9A,0x9C,0xA8,0xAA) else {'VANOS'} if k in(0x18,0x1A,0x1E,0x20) else {'накопление'} if k==0xB4 else set())
    nm=(nm[0],(M if nm[1] in(X,M) else K+', подтверждено в модели') if seen else (X if nm[1]==M and k!=0x06 else nm[1]))
    X1=show(xs) if xs else ('','');Y1=show(ys) if ys else ('','');size=f'{xs[1]}x{ys[1]}' if ys else str(xs[1] if xs else sz)
    rows.append([f'{o:04X}',f'{p:04X}',sz,ty,size,nm[0],nm[1],un,*X1,*Y1,f'{p+h:04X}' if ty!='ось' else '',', '.join(res[o]['use']),text(res[o]) if ty!='ось' else ''])
    J.append(dict(idx=o,addr=p,size=sz,type={'ось':'axis','строка':'row'}.get(ty,ty),name=nm[0],name_source=nm[1],formula=un,data=p+h if ty!='ось' else None,x=xs and dict(cell=xs[0],bp=xs[2]),y=ys and dict(cell=ys[0],bp=ys[2]),read_in=res[o]['use'],effect=rows[-1][-1]))
out=sys.argv[1]
with open(out+'.csv','w',encoding='utf-8-sig',newline='') as f:
    c=csv.writer(f,delimiter=';');c.writerow('номер;адрес ПЗУ;байт;тип;размер;название;откуда название;пересчёт;ось X;точки X;ось Y;точки Y;адрес данных;когда читалась в модели;что изменилось при +20 %'.split(';'));c.writerows(rows)
json.dump(J,open(out+'.json','w',encoding='utf-8'),ensure_ascii=False,indent=0)
for r in rows:
    if r[5] or r[14] not in('','не читалась','не замечено'): print(r[0],r[1],r[4],'|',r[5],'|',r[14])
