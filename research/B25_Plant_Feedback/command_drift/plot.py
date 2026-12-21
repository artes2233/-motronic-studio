from pathlib import Path
import json,sys,html
d=json.loads(Path(sys.argv[1]).read_text())
a=d['arms'];ref=a[0]['rows']
out=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1180 850" role="img" aria-label="Контроль РХХ B25">','<rect width="1180" height="850" fill="#121a23"/>']
fg='#e9f0f5';sub='#a8b9c9';axis='#476075';teal='#57dfc8';violet='#c1a6ff';orange='#ffbe72';gray='#aab8c3'
def tx(x,y,s,sz=17,c=fg):
    out.append(f'<text x="{x}" y="{y}" fill="{c}" font-family="system-ui, DejaVu Sans, sans-serif" font-size="{sz}">{html.escape(s)}</text>')
def ln(x1,y1,x2,y2,c=axis):
    out.append(f'<line x1="{x1}" x2="{x2}" y1="{y1}" y2="{y2}" stroke="{c}" stroke-width="1"/>')
def axisbox(x,y,w,h,xx,yy,xticks,yticks):
    for t in yticks:
        Y=y+h-(t-yy[0])*h/(yy[1]-yy[0]);ln(x,Y,x+w,Y);tx(x-48,Y+5,f'{t:g}',13,sub)
    for t in xticks:
        X=x+(t-xx[0])*w/(xx[1]-xx[0]);ln(X,y,X,y+h);tx(X-10,y+h+21,f'{t:g}',13,sub)
def curve(x,y,w,h,xx,yy,points,c):
    sl=' '.join(f'{x+(t-xx[0])*w/(xx[1]-xx[0]):.1f},{y+h-(v-yy[0])*h/(yy[1]-yy[0]):.1f}' for t,v in points
        if xx[0]<=t<=xx[1])
    out.append(f'<polyline points="{sl}" fill="none" stroke="{c}" stroke-width="2.1"/>')
tx(45,50,'Что делает РХХ при неизменных входах',30)
tx(45,82,'Виртуальный 405 / 7951 • 12 МГц • ОЖ 82 °C • впуск 20 °C • ДПДЗ закрыт',16,sub)
x,y,w,h=95,130,1000,222
span=(0,55);dut=(0,70)
tx(x,111,'Доли времени HIGH, %',15,sub)
axisbox(x,y,w,h,span,dut,range(0,56,5),range(0,71,10))
for k,c in [('hso2',teal),('hso3',violet),('diff',orange)]:
    points=[(r['t_s'],100*r[k]) for r in ref[::5]]
    curve(x,y,w,h,span,dut,points,c)
tx(98,406,'HSO2',16,teal);tx(205,406,'HSO3',16,violet);tx(313,406,'HSO3 − HSO2 (п.п.)',16,orange);tx(843,405,'Время после пусковой ленты, с',15,sub)
tx(45,454,'Одинаковая ступень 840 → 760 / 920 → 840 об/мин',24)
tx(45,480,'Отклонение HSO3 − HSO2 от синхронного контроля, п.п. • ДМРВ неизменен',15,sub)
paired=[]
for r in a[1:]:
    j=r['at']; q=r['rows']
    points=[(round((i-j)*.04,2),100*(q[i]['diff']-ref[i]['diff'])) for i in range(j-25,j+175,3)]
    paired.append((r,points))
m=max(1.,max(abs(z) for _,pts in paired for _,z in pts))
import math
tmax=max(1,math.ceil(m))
xx=(-1,7); yy=(-tmax,tmax)
for idx,t in enumerate((50,1100)):
    xx0=96+idx*530
    axisbox(xx0,540,460,178,xx,yy,range(-1,8),[-tmax,-tmax/2,0,tmax/2,tmax])
    tx(xx0,518,f'Ступень через {t*.04:g} с',19)
    for arm,points in paired:
        if arm['at']==t:curve(xx0,540,460,178,xx,yy,points,teal if arm['rpm_pulse']==760 else violet)
tx(96,780,'↓ 760 об/мин',16,teal);tx(258,780,'↑ 920 об/мин',16,violet);tx(878,780,'Время после ступени, с',15,sub)
tx(50,825,'Это логический сигнал до силового ключа, не замер открытия реального клапана.',15,sub)
out.append('</svg>')
print('\n'.join(out))

