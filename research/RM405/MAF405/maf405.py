"""Offline 7951 analysis. Standard library, Python 3.10+. Never patches firmware."""
import argparse, csv, math, struct, json, hashlib
from pathlib import Path
from statistics import median, mean
from collections import Counter, defaultdict
from datetime import datetime
from bisect import bisect_left

def require(ok,msg):
    if not ok: raise ValueError(msg)

def rows(path):
    with Path(path).open(encoding="utf-8-sig",newline="") as f:
        first=f.readline()
        f.seek(0)
        reader=csv.DictReader(f,delimiter=";" if ";" in first else ",")
        reader.fieldnames=[k.strip().lower() for k in reader.fieldnames]
        for r in reader:
            require(None not in r and None not in r.values(),"Повреждён CSV")
            yield {k:v.strip() for k,v in r.items()}

def num(s):
    v=float(str(s).replace(",","."))
    require(math.isfinite(v),"NaN/Inf")
    return v

def integer(s):
    v=num(s)
    require(v.is_integer(),"Требуется целое")
    return int(v)

def pairs(path,x,y):
    p=sorted((num(r[x]),num(r[y])) for r in rows(path))
    require(len(p)>=2 and all(b[0]>a[0] for a,b in zip(p,p[1:])),"Нужны различные точки "+x)
    return p

def fit(p):
    x,y=zip(*p)
    require(len(p)>=3 and all(0<v<255 for v in y),"Для прямой нужны ≥3 ненасыщенные точки")
    u,v=mean(x),mean(y)
    k=sum((a-u)*(b-v) for a,b in p)/sum((a-u)**2 for a in x)
    require(k>0,"Наклон АЦП должен быть положительным")
    b=v-k*u
    return k,b,[round(y-k*x-b,4) for x,y in p]

def interp(p,x):
    j=bisect_left(p,(x,))
    if j==0:return p[0][1]
    if j==len(p):return p[-1][1]
    a,b=p[j-1];c,d=p[j]
    return b+(d-b)*(x-a)/(c-a)

def monotone(values):
    # Pool adjacent violators, equal weights
    blocks=[]
    for v in values:
        blocks.append((v,1))
        while len(blocks)>1 and blocks[-2][0]>blocks[-1][0]:
            b,n=blocks.pop();a,m=blocks.pop()
            blocks.append(((a*m+b*n)/(m+n),m+n))
    return [v for v,n in blocks for _ in range(n)]

def smooth(y):
    for _ in range(3):
        y=[y[0]]+[(a+2*b+c)/4 for a,b,c in zip(y,y[1:],y[2:])]+[y[-1]]
    return y

def group(a,base):
    rejected=Counter(); bins=defaultdict(list); prev=None
    data=list(rows(a.log))
    require(data,"Пустой лог")
    keys=set(data[0])
    require("ect" in keys or a.ect_map,"Нужен ect в °C либо --ect-map для сырого coolant")
    temp=pairs(a.ect_map,"coolant","ect") if a.ect_map else None
    for key,alt in [('time','utc'),('afr','aem_afr'),('rpm','rpm_x4'),('tps','tps'),('maf_adc','maf_adc')]:
        require(key in keys or alt in keys,"Нет поля "+key)
    require("afr_target" in keys or a.target,"Нужен afr_target либо --target")
    require("flags4006" in keys or "mode" in keys,"Нужен mode либо flags4006")
    if a.tl_map:
        require(a.alpha,"--tl-map применяется вместе с --alpha")
        grid=defaultdict(list)
        for r in rows(a.tl_map):
            grid[num(r["rpm"])].append((num(r["tps"]),num(r["tl_model"])))
        for line in grid.values():line.sort()
        axes=[[x for x,y in line] for line in grid.values()]
        require(len(grid)>=2 and len(axes[0])>=2 and all(x==sorted(set(axes[0])) for x in axes),"Нужна прямоугольная сетка RPM × TPS")
        def tl(rpm,tps):
            require(min(grid)<=rpm<=max(grid) and axes[0][0]<=tps<=axes[0][-1],"За границами Alpha-N")
            return interp([(x,interp(grid[x],tps)) for x in sorted(grid)],rpm)
    if a.alpha:require("tl_model" in keys or a.tl_map,"Нужен tl_model, подтверждённый расчётом")
    require(not any(r.get("op") in ("2","3") for r in data),"Разделите лог по правкам и сбросам")
    for r in data:
        try:
            if r.get("op","0")!="0":prev=None;rejected["service"]+=1;continue
            t=num(r["time"]) if "time" in r else datetime.fromisoformat(r["utc"].replace("Z","+00:00")).timestamp()
            rpm=num(r["rpm"]) if "rpm" in r else num(r["rpm_x4"])/4
            i=integer(r["maf_adc"]);tps=num(r["tps"])
            if "ect" in r:ect=num(r["ect"])
            else:
                c=num(r["coolant"]);require(temp[0][0]<=c<=temp[-1][0],"coolant")
                ect=interp(temp,c)
            afr=num(r.get("afr",r.get("aem_afr")))
            goal=num(r.get("afr_target",a.target))
            mode=("alpha" if integer(r["flags4006"])&4 else "maf") if "flags4006" in r else r["mode"].lower()
            if "aem_age_ms" in r:require(0<=num(r["aem_age_ms"])<=300,"age")
            require(0<=i<=255 and rpm>0 and goal>0 and afr>0,"range")
            ref=(tl(rpm,tps) if a.tl_map else num(r["tl_model"]))*rpm*a.alpha if a.alpha else base[i]
            require(ref>0,"raw")
            if any(integer(r.get(k,0)) for k in ("cut","misfire","closed_loop","invalid")):reason="flags"
            elif mode!=("alpha" if a.alpha else "maf"):reason="mode"
            elif ect<75:reason="cold"
            elif not 5<=afr<=20:reason="afr"
            elif not 0.6<=afr/goal<=1.4:reason="ratio"
            elif not a.alpha and "maf_avg" in r and not 20<=num(r["maf_avg"])<=3000:reason="maf_avg"
            else:reason=""
            if reason:rejected[reason]+=1;prev=None;continue
            old=prev;prev=(t,tps,rpm,i)
            if old is None or not 0<t-old[0]<=a.gap:
                start=t;rejected["gap"]+=1;continue
            dt=t-old[0]
            if abs(tps-old[1])/dt>a.dtps or abs(rpm-old[2])/dt>a.drpm or abs(i-old[3])>2:
                start=t;rejected["transient"]+=1;continue
            if t-start<a.settle:rejected["settling"]+=1;continue
            bins[i].append((afr/goal,ref*afr/goal))
        except (ValueError,TypeError,KeyError,OverflowError):
            prev=None;rejected["invalid"]+=1
    points=[];anchors={};counts={};ratios={}
    for i,s in bins.items():
        mid=median(v for _,v in s);mad=median(abs(v-mid) for _,v in s)
        good=[(f,v) for f,v in s if abs(v-mid)<=max(3.5*1.4826*mad,mid*.02)]
        rejected["outliers"]+=len(s)-len(good)
        counts[i]=len(good);points.extend((i,v) for _,v in good)
        ratios[i]=median(f for f,v in good)
        if len(good)>=a.minimum:anchors[i]=median(v for f,v in good)
    return anchors,counts,points,ratios,rejected

def ranges(indices):
    runs=[]
    for i in indices:
        if not runs or runs[-1][1]+1!=i:runs.append([i,i])
        else:runs[-1][1]=i
    return ", ".join(str(a) if a==b else f"{a}–{b}" for a,b in runs) or "нет"

def plot(path,base,y,points,title):
    top=max(base+y+[v for i,v in points]+[1])*1.06
    X=lambda i:80+i*4
    Y=lambda v:540-440*v/top
    s=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1140 620" font-family="Segoe UI, sans-serif" fill="#18334a">',
       '<rect width="1140" height="620" fill="#fff"/>',
       f'<text x="80" y="38" font-size="22">{title}</text>',
       '<text x="80" y="72" fill="#63768a">Пунктир — до</text><text x="260" y="72" fill="#007769">Сплошная — после</text><text x="490" y="72" fill="#bb5600">Точки — лог</text>']
    for j in range(6):
        h=540-88*j
        s.append(f'<path d="M80 {h}H1100" stroke="#dee7ed"/><text x="70" y="{h+5}" text-anchor="end">{round(top*j/5)}</text>')
    for i in [0,32,64,96,128,160,192,224,255]:
        s.append(f'<text x="{X(i)}" y="566" text-anchor="middle">{i}</text>')
    for i,v in points:s.append(f'<circle cx="{X(i)}" cy="{Y(v):.2f}" r="3" fill="#df7100" opacity=".45"/>')
    for arr,color,dash in [(y,"#007769","none"),(base,"#63768a","6 5")]:
        coords=" ".join(f"{X(i)},{Y(v):.2f}" for i,v in enumerate(arr))
        s.append(f'<polyline fill="none" stroke="{color}" stroke-width="2.5" stroke-dasharray="{dash}" points="{coords}"/>')
    path.write_text("".join(s)+'<text x="560" y="601">MAF_ADC</text><text x="14" y="94">raw</text></svg>',encoding="utf8")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('base','divider','donor','log','ect-map','tl-map'):
        p.add_argument('--'+name,type=Path)
    p.add_argument('--out',type=Path,default=Path('result'))
    for key,default in dict(target=None,alpha=None,dtps=10,drpm=200,gap=1,settle=1,dnew=None,ddonor=None).items():
        p.add_argument('--'+key,type=num,default=default)
    p.add_argument('--minimum',type=int,default=5)
    a=p.parse_args()
    require(a.minimum>=1 and a.settle>=0 and min(a.gap,a.drpm,a.dtps)>0,"Проверь фильтры")
    require(a.alpha is None or (a.alpha>0 and a.log and not a.donor),"--alpha требует положительный масштаб и лог без донора")
    require(not a.log or not a.log.name.upper().startswith('DEMO_'),"Демоданные не являются замером")
    if a.base:
        pairs0=pairs(a.base,'adc','raw')
        require([x for x,y in pairs0]==list(range(256)),"Нужны все 256 точек")
        base=[integer(y) for x,y in pairs0]
    else:
        b=(Path(__file__).resolve().parent/'reference512.bin').read_bytes()
        base=list(struct.unpack('<256H',b))
    require(min(base)>=0 and max(base)<=65535 and base==sorted(base),"База должна быть монотонной uint16")
    info={"base_sha256":hashlib.sha256(struct.pack('<256H',*base)).hexdigest()}
    ix=range(256);start=base.copy();scope=set()
    if a.divider:
        measures=pairs(a.divider,"volts","adc")
        k,b,res=fit(measures)
        info.update(slope=k,intercept=b,residuals_adc=res)
        if max(map(abs,res))>2:info["linearity_warning"]="Остаток больше 2 кодов АЦП"
    if a.donor:
        require(a.divider and a.dnew and a.ddonor and min(a.dnew,a.ddonor)>0,"Нужны измерения делителя и диаметры")
        d=pairs(a.donor,"volts","raw")
        require(all(v>=0 for u,v in d),"Отрицательный расход")
        scale=(a.dnew/a.ddonor)**2
        for i in ix:
            u=(i-b)/k
            if max(d[0][0],measures[0][0])-1e-8<=u<=min(d[-1][0],measures[-1][0])+1e-8:
                start[i]=scale*interp(d,u);scope.add(i)
        require(len(scope)>1,"Нет перекрытия донора и измерений")
        info["donor_adc"]=ranges(sorted(scope))
        info["area_ratio"]=scale
        start=monotone(start)
        require(all(start[i]==base[i] for i in ix if i not in scope),"Донор конфликтует с краями базы. Нужны дополнительные точки")
    before=[round(v) for v in start]
    y=before.copy();counts={};ratios={};points=[];anchors={}
    if a.log:
        anchors,counts,points,ratios,rej=group(a,before)
        info["rejected"]=dict(rej)
        info["low_coverage"]=ranges(i for i in ix if i not in anchors)
        info["accepted"]=len(points)
        info["supported"]=ranges(sorted(anchors))
        # Smooth local residuals only. No extrapolation across unobserved regions.
        delta=smooth([anchors.get(i,before[i])-before[i] for i in ix])
        for i in anchors:
            w=min(1,min((abs(i-j) for j in ix if j not in anchors),default=4)/4)
            y[i]+=w*delta[i]
        # Freeze unsampled neighbours to prevent extrapolation.
        for i in anchors:
            lo=next((before[j] for j in range(i-1,-1,-1) if j not in anchors),0)
            hi=next((before[j] for j in range(i+1,256) if j not in anchors),65535)
            y[i]=min(hi,max(lo,y[i]))
        y=monotone(y)
        info["limited_adc"]=ranges(i for i in ix if i in anchors and abs(y[i]-anchors[i])>max(1,.05*anchors[i]))
    out=a.out
    require(not any(p.resolve().parent==out.resolve() for p in (a.base,a.log,a.divider,a.donor,a.tl_map,a.ect_map) if p),"Для результата выберите отдельную папку")
    out.mkdir(parents=True,exist_ok=True)
    final=[round(v) for v in y]
    require(0<=min(final) and max(final)<=65535 and final==sorted(final),"Значения вне uint16 или не монотонны")
    changed=final!=before
    name='alpha_estimate' if a.alpha else 'corrected' if a.log else 'donor_estimate' if a.donor else 'reference'
    if a.log and not changed:name='unchanged'
    info.update(status=name,raw_below_20=ranges(i for i in ix if final[i]<20),
                raw_above_3000=ranges(i for i in ix if final[i]>3000),
                max_step=max(v-u for u,v in zip(final,final[1:])))
    def export(label,t):
        bb=struct.pack('<256H',*t)
        (out/(label+'.hex')).write_text('\n'.join(bb[j:j+16].hex(' ').upper() for j in range(0,512,16))+'\n',encoding='ascii')
        (out/(label+'.json')).write_text(json.dumps(t),encoding='ascii')
        (out/(label+'.csv')).write_text('adc;raw\n'+''.join(f'{i};{v}\n' for i,v in enumerate(t)),encoding='ascii')
    if a.log and not anchors:info["warning"]="Нет достаточных опор. Коррекция не выполнена."
    if not a.log:info["coverage"]="Лог отсутствует. Нет проверенных участков."
    if a.donor:export('start',before)
    export(name,final)
    with (out/'coverage.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f,delimiter=';');w.writerow('adc base start samples median_factor raw_anchor result'.split())
        for i in ix:w.writerow([i,base[i],before[i],counts.get(i,0),ratios.get(i,''),anchors.get(i,''),final[i]])
    title={'reference':'Исходная кривая 7951 · без лога','unchanged':'Нет подтверждённых изменений','alpha_estimate':'Оценка Alpha-N · проверить масштаб','donor_estimate':'Предварительная кривая донора','corrected':'Расчёт по AFR · проверить покрытие'}[name]
    plot(out/'curve.svg',before if a.log else base,final,points,title)
    report=json.dumps(info,ensure_ascii=False,indent=2)
    (out/'report.json').write_text(report,encoding='utf8')
    print(report)

if __name__=='__main__':main()
