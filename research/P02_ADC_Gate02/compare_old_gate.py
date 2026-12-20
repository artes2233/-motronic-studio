import sys,zipfile
sys.path.insert(0,sys.argv[2]);from adc_gate import audit
with zipfile.ZipFile(sys.argv[1]) as z:
 for k in ('base','adc','rpm'):
  t=z.read(k+'/scenario.csv');lines=z.read(k+'/adc_conversions.csv').splitlines(keepends=True);i=next(i for i,s in enumerate(lines) if i>100 and b';da4e;' in s);d=next(i for i,s in enumerate(lines) if i>100 and b';db12;' in s)
  for label,idx in [('primary',{i}),('secondary',{i+1}),('pair',{i,i+1}),('DB12',{d}),('final',{len(lines)-1})]:
   b=b''.join(s for j,s in enumerate(lines) if j not in idx);r=audit(t,b,k);assert r['status']=='CONSISTENT';print(k,label,'old gate CONSISTENT with missing rows (expected scope limitation)')
