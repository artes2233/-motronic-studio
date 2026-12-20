from pathlib import Path
import csv,json,hashlib,subprocess,os
D=Path(__file__).resolve().parent
E=D.parent/'ENG7951'
docs=D.parent/'docs'
T=D/'Banks'
T.mkdir(exist_ok=True)
raw=(E/'inputs/old7951.dat').read_bytes()[:32768]
names={9:'Задержка форсунок',33:'Alpha-N',70:'УДК · шаг 4652',71:'УДК · скачок 4653',72:'УДК · вычет 4654',73:'УДК · задержка 464D',74:'УДК · порог 4650',75:'УДК · порог 4651'}
names.update({46:'Ветка A28C',47:'Ветка A2A6',49:'Ветка A2EF',50:'Поправка A323',51:'Ветка A300',52:'Поправка A323',53:'Ветка A2DF',54:'Множитель A323',55:'Ветка BB.4 = 0',56:'Ветка BB.4 = 1',57:'Ветка B6.0 = 1',58:'Ветка B6.0 = 0',59:'Множитель 4623',60:'Расчёт 4623',61:'Расчёт 4623',62:'Значение 445A',63:'Ветка B7AB',64:'Ветка B79B',65:'Ветка B7A2',66:'Ветка B7C6',67:'Пуск 8EBC',68:'Сравнение 47B0',69:'Накопитель 47AE',76:'Порог A7.6',77:'Ветка R9E.4 = 0',78:'Ветка R9E.4 = 1',79:'Инициал. 44F4',80:'Инициал. 44F4',81:'Сумма 44F4',82:'Сумма 44F4',83:'Расчёт 44F6',84:'Значение 4656',85:'Предел 44FA',86:'Расчёт RAA',87:'Сравнение 465A',88:'Выбор D389',89:'Выбор D389',90:'Пуск D37D',91:'Ветка D39C',92:'Порог C0.1',93:'Значение 46D0',94:'Порог 46CF.4',95:'Расчёт 4669',96:'Расчёт 4668',97:'Расчёт 4507',98:'Значение 4622',99:'Пара 4526/28'})
names.update({1:'Входы D0 / D4',2:'Порог CD 9738',3:'Порог CD 9772',4:'Порог CD 97AB',5:'Запись 4498',6:'Запись 449A',7:'Смещение 44D6',8:'Предел 44D2',10:'4662 • B6.1 = 0',11:'4662 • 4642 ≤ порог',12:'4662 • 4642 > порог',13:'Ветка 9673',14:'Множитель 983C',15:'Ветка 9954',16:'Ветка 995D',17:'Множитель 9986',18:'Множитель 9963',19:'Ветка 9972',20:'Ветка 9986 A',21:'Ветка 9986 B',22:'Множитель 99E2',23:'Сумма 9A19',24:'Сумма 9A19',25:'9A55 • B6.1 = 1',26:'9A55 • B6.0 = 1',27:'9A55 • B6.0 = 0',28:'Множитель 9861',29:'Множитель 9877',30:'9887 / 98D9',31:'Множитель 98C3',32:'Множитель 98E9',34:'Значение 4665',35:'Значение 4666',36:'Множитель 96ED',37:'Множитель 96ED',38:'Значение 46D6',39:'Значение 46D5',40:'Сумма A1E7',41:'Сумма A1E7',42:'Значение 46DD',43:'Значение 46DE',44:'Значение 46DA',45:'Значение 46DB',46:'Смещение 445C',48:'Пуск A2D0'})
slots={int(r['idx']):r['matching_descriptors'] for r in csv.DictReader((docs/'map_execution.csv').open(encoding='utf-8-sig'),delimiter=';') if r['bank']=='RM_mine'}
import re
def refs(i):
 sites=[]
 for addr in slots[i].split(','):
  a=int(addr,16)
  for hit in re.finditer(re.escape(b'\xa1'+a.to_bytes(2,'little')+b'\x1a'),raw[:0x6a00]):sites.append('%04X'%(hit.start()+32768))
 return ', '.join(sites)
maps=[]
for r in csv.DictReader((docs/'RM_mine_catalog.csv').open(encoding='utf-8-sig'),delimiter=';'):
 i=int(r['idx']);h=int(r['header_file'],16);p=int(r['data_file'],16);x,y=map(int,r['size'].split('×'))
 assert int.from_bytes(raw[0x78ce+2*i:0x78d0+2*i],'little')==h+32768
 maps.append(dict(id=i,descriptor=slots[i],sites=refs(i),name=names.get(i,'Карта '+str(i)),axes=r['axes'],header=h,pos=p,x=x,y=y))
assert len(maps)==99 and sum(m['x']*m['y'] for m in maps)==1565
(D/'Catalog3.json').write_text(json.dumps(maps,ensure_ascii=False,indent=1),encoding='utf8')
profiles={'Личная 7951':(D.parent/'RM_mine.bin').read_bytes()[32768:],'Старая 7951':raw,'7951 CFAF':(D.parent/'RM_951.bin').read_bytes()[32768:]}
for name,path in [('Стенд 2400','ENG7951_BENCH_64K.bin'),('FAST 14400','FAST14400/ENG7951_FAST14400_64K.bin'),('УДК 2400','UDK/2400/ENG7951_UDK_2400.bin'),('УДК 14400','UDK/14400/ENG7951_UDK_14400.bin')]:
 profiles[name]=(E/path).read_bytes()[:32768]
from verify_limits import verify
from check_flags import audit,knots
for k,b in profiles.items():
 audit(b);print(k,knots(b,maps),verify(b))
 assert sum(b[:0x6a00])%65536==int.from_bytes(b[0x7ffc:0x7ffe],'little')
 (T/(k+'.dat')).write_bytes(b)
from scalars import catalogue
params=catalogue(profiles)
for m in maps:
 i=m['id']
 m['group']=next((label for label,ids in [('УДК',range(70,76)),('ДМРВ',[33,8]),('Угол',range(46,63)),('Пуск',[67,81,82,87,90]),('Впрыск',[7,9,10,11,12,13,14,*range(15,33)]),('Температура',[1,2,3,4,5,6])] if i in ids),'Прочие')
 m['related']=','.join('%04X'%v['pos'] for v in params if str(i) in v['related'].split(','))
(D/'Catalog3.json').write_text(json.dumps(maps+params,ensure_ascii=False,indent=1),encoding='utf8')
def hash(b):return hashlib.sha256(b).hexdigest()
(D/'Known.cs').write_text('static class Known {public const string Catalog="'+hash((D/'Catalog3.json').read_bytes())+'";public const string Reads="'+hash((D/'scalar_reads.csv').read_bytes())+'";public static string[] Banks={'+','.join('"'+hash(b)+'"' for b in profiles.values())+'};}')
w=Path(os.environ['windir'])/'Microsoft.NET/Framework64/v4.0.30319'
subprocess.run([w/'csc.exe','/nologo','/codepage:65001','/target:winexe','/out:MotronicStudio31.exe','/r:System.Web.Extensions.dll','/r:System.Xaml.dll',*['/r:'+str(w/'WPF'/(x+'.dll')) for x in ['PresentationFramework','PresentationCore','WindowsBase']],'Known.cs','Studio.cs','Logs.cs','Parameters.cs'],check=True)
subprocess.run([D/'MotronicStudio31.exe','--test'],check=True,timeout=40)
print((D/'test.txt').read_text())
