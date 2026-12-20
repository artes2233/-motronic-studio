from pathlib import Path
import csv,json,struct
import numpy as np
from scipy.optimize import differential_evolution
p=Path(__file__).resolve().parent
rows=[z for z in csv.DictReader((p/'plot_points.csv').open()) if z['class']=='blue marker']
V=np.array([float(z['V'])for z in rows]); Q=np.maximum(0,np.array([float(z['kg_h'])for z in rows]))
data=(p.parent/'stock25/b20/7951.bin').read_bytes()
lutv=np.array(struct.unpack_from('<256H',data,0xebfc-0x8000))
U=np.arange(256)
def pred(param,vs,div):
    g,x0=param[:2]
    k=div or param[2]
    return np.interp(np.clip(g*(vs-x0),0,255),U,lutv)/k
def model(sel,div,vrange=(5,250)):
    bounds=[vrange,(-2,4.5)]+([] if div else [(1,20)])
    loss=lambda x:np.mean((pred(x,V[sel],div)-Q[sel])**2)
    z=differential_evolution(loss,bounds,seed=4095,tol=1e-9,polish=True)
    return z.x, float(z.fun)**0.5
def run(vrange):
    out={}
    for div in (4,8,None):
        label=str(div or 'free')
        params,error=model(list(range(8)),div,vrange)
        fixed_pred=pred(params,V,div)
        cv_rows=[]
        for i in range(8):
            m,_=model([j for j in range(8)if j!=i],div,vrange)
            cv_rows.append({'v':float(V[i]),'q_ref':float(Q[i]),'q_hat':float(pred(m,V[i:i+1],div)[0]),'gain':float(m[0]),'axis_zero_v':float(m[1]),'divider':float(div or m[2])})
        out[label]={'gain':float(params[0]),'axis_zero_v':float(params[1]),'offset_codes':-float(params[0]*params[1]),'divider':float(div or params[2]),'rmse_train':error,'pred_train':list(map(float,fixed_pred)), 'rmse_loocv':float(np.mean([(r['q_hat']-r['q_ref'])**2 for r in cv_rows])**0.5),'loocv':cv_rows}
    return out
payload={"broad_gain_codes_per_volt_5_250":run((5,250)), "conditional_at_most_51_2_codes_per_volt":run((5,51.2))}
print(json.dumps(payload,indent=2))
