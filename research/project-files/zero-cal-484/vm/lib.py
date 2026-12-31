from cl import *
import os
HERE=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CALS=('M60B30_730i_E38_1995-06','M60B30_1427429','M60B40_740iL_E38_1995-12','M60B40_1427441')
CAL=os.environ.get('CAL',CALS[0])                       # какой образ проверять: CAL=имя папки python3 тест.py
FAST=int(os.environ.get('FAST','10400'))                # скорость для проверок, где она не задана: 10400, 18750 или 31250
SRC=f'{HERE}/{CAL}/484_{CAL}_исходная.bin';IMG=f'{HERE}/{CAL}/484_{CAL}_ZERO_CAL_R1_%d.bin'
DIRR=0x1A80;SLOT=0x1B84
PTS=[(850,200,100),(1500,300,200),(2500,500,400),(4000,700,700),(5500,850,900),(3000,60,90),(900,200,100)]
def crank(e):
    # у самой заводской прошивки на первых оборотах указатель 1630 иногда ещё не задан, и ЭБУ перезапускается (сток так же, см. t6); здесь он задан заранее
    e('w 1630 1c 16');e('rpm 250')
def start(e): e('run 500');crank(e);e('run 1200');e('ramp 850 500');e('run 1500')
def out(e):
    """физические выходы: угол искры, накопление, впрыск по обмену со второй микросхемой, скважность клапана ХХ"""
    F=[(int(x.split(':')[0]),float(x.split(':')[1])) for x in e('hev 0 160').split() if x.endswith(':0')]
    C=[(int(x.split(':')[0]),int(x.split(':')[2])&int(x.split(':')[3])) for x in e('coil 80').split()]
    nx=lambda t:next((f for f in F if f[0]>t),None)
    sp=[nx(t) for t,on in C if not on and nx(t)];st=[nx(t) for t,on in C if on and nx(t)]
    a=sorted(x[1]%90 for x in sp);dw=sorted(min(t-q for q,_ in st if q<t) for t,_ in sp if any(q<t for q,_ in st))
    L=[bytes.fromhex(x) for x in e('link 16').split()[:16] if len(x)==20];inj=sorted(l[8]|l[9]<<8 for l in L)
    m=lambda v:sum(v)/len(v) if v else 0
    return round(m(a),1),round(m(dw)),round(m(inj))
def meas(e,comm=False,pts=PTS):
    r=[]
    for rpm,maf,tps in pts:
        e(f'adc 2 {tps}');e(f'adc 0 {maf}');e(f'ramp {rpm} 500');e('run 1200');e('hso')
        if comm:
            for _ in range(12): assert e.cmd([6]) is not None
        else: e('run 600')
        h=[tuple(map(float,x.split(','))) for x in e('hso').split()]
        r.append(out(e)+(round(h[2][1]/max(1,h[2][1]+h[3][1]),3),e.w(0x161a)))
    return r
