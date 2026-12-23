from pathlib import Path
import json,sys
from statistics import mean
d=json.loads(Path(sys.argv[1]).read_text())
ref=d['arms'][0]['rows']
def avg(z,k):return mean(r[k] for r in z)
def bounds(z,k):return [min(r[k] for r in z),max(r[k] for r in z)]
def pp(v):return round(100*v,3)
steady=next((j for j in range(len(ref)-49)
             if max(r['diff'] for r in ref[j:])-min(r['diff'] for r in ref[j:])<=.005),None)
records=[]
for start in [0,25,50,100,150,250,375,500,625,750,875,1000,1100,1250,1350]:
    s=ref[start:start+25]
    records.append(dict(t_s=s[0]['t_s'],model_rpm=avg(s,'input_rpm'),cd=round(avg(s,'ecu_cd_rpm'),1),hso2=pp(avg(s,'hso2')),hso3=pp(avg(s,'hso3')),
      delta=pp(avg(s,'diff')),B6_1=sum(x['idle'] for x in s),F0BB=sum(x['map25'] for x in s),F802=sum(x['map87'] for x in s),
      r465a=bounds(s,'at465a'),r4006=bounds(s,'at4006'),cb=bounds(s,'cb_raw')))
pulses=[]
for a in d['arms'][1:]:
    q=a['rows']; j=a['at']
    assert q[:j]==ref[:j]
    diff=[q[i]['diff']-ref[i]['diff'] for i in range(len(q))]
    pulses.append(dict(t_s=q[j]['t_s'],input_rpm=a['rpm_pulse'],cd_mean=round(avg(q[j:j+50],'ecu_cd_rpm'),1),
      diff_first_1s_pp=pp(mean(diff[j:j+25])),diff_last_1s_pp=pp(mean(diff[j+25:j+50])),
      diff_2s_after_pp=pp(mean(diff[j+75:j+100])),
      first_sustained_back_to_control_s=next((round((i-j-50)*.04,2) for i in range(j+50,len(q)-24)
        if max(abs(x) for x in diff[i:i+25])<=.005),None)))
out={k:v for k,v in d.items() if k!='arms'}
out.update(steady_start_s=(ref[steady]['t_s'] if steady is not None else None),
  steady_definition='HSO3-HSO2 total range <= 0.5 percentage point from this tick through end; at least 2 s',
  sample_rows=records,pulses=pulses,arms=[{k:v for k,v in a.items() if k!='rows'} for a in d['arms']])
print(json.dumps(out,indent=2))

