export function assess(p, runs, authenticate) {
  const N=(ok,m)=>{if(!ok)throw Error(m)}, F=Number.isFinite;
  const K=(x,k)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).sort().join()===k.split(' ').sort().join();
  const T=x=>typeof x==='string'&&x.trim();
  N(K(p,'period jitter baseline load recovery band onset settle')&&Object.values(p).every(x=>F(x)&&x>0)&&p.jitter<p.period&&p.baseline>=3*p.period&&p.load>=3*p.period&&p.recovery>=p.settle,'SPEC');
  N(Array.isArray(runs)&&runs.length===2&&typeof authenticate==='function','RUN_COUNT');
  const R=new Set,C=new Set,Q=new Set,L=new Set;
  return runs.map(r=>{
    N(K(r,'engine firmware run capture split receipt channel timebase units step release samples')&&r.engine==='M50B25'&&T(r.firmware)&&r.firmware===runs[0].firmware&&r.channel==='RPM_ACTUAL_MEASURED'&&r.units==='rpm'&&r.timebase==='monotonic_elapsed_s'&&[r.run,r.capture,r.receipt].every(T)&&['calibration','holdout'].includes(r.split)&&!R.has(r.run)&&!C.has(r.capture)&&!Q.has(r.receipt)&&!L.has(r.split),'PROVENANCE');
    N(authenticate(r)===true,'UNVERIFIED_MEASUREMENT');
    R.add(r.run);C.add(r.capture);Q.add(r.receipt);L.add(r.split);
    N(F(r.step)&&r.step>=p.baseline&&F(r.release)&&r.release-r.step>=p.load&&Array.isArray(r.samples),'EVENT_TIME');
    const S=r.samples;let jitter=0,gaps=0;
    S.forEach((s,i)=>{N(K(s,'t rpm')&&F(s.t)&&s.t>=0&&F(s.rpm)&&s.rpm>=0&&s.rpm<=12000,'SCHEMA');if(i){const d=s.t-S[i-1].t;N(d>0,'ORDER');if(d>=1.5*p.period)gaps++;else if(Math.abs(d-p.period)>p.jitter)jitter++;}});
    const a=S.filter(x=>x.t>=r.step-p.baseline&&x.t<r.step),b=S.filter(x=>x.t>=r.step&&x.t<r.release),c=S.filter(x=>x.t>=r.release&&x.t<=r.release+p.recovery);
    const cover=(x,s,e)=>x.length>=3&&x[0].t-s<=p.period+p.jitter&&e-x.at(-1).t<=p.period+p.jitter;
    if(gaps||jitter||!cover(a,r.step-p.baseline,r.step)||!cover(b,r.step,r.release)||!cover(c,r.release,r.release+p.recovery))return{run:r.run,split:r.split,status:'INSUFFICIENT_TIMING',gaps,jitter};
    const z=a.map(x=>x.rpm).sort((i,j)=>i-j),idle=(z[Math.floor((z.length-1)/2)]+z[Math.floor(z.length/2)])/2,nadir=Math.min(...b.map(x=>x.rpm)),onset=b.find(x=>idle-x.rpm>=p.onset),spread=x=>Math.max(...x.map(s=>s.rpm))-Math.min(...x.map(s=>s.rpm));
    const j=c.findIndex((x,i)=>{const end=c.findIndex((s,q)=>q>=i&&s.t-x.t>=p.settle-1e-9);return end>=i&&c.slice(i,end+1).every(s=>Math.abs(s.rpm-idle)<=p.band)}),tail=c.filter(x=>x.t>=r.release+p.recovery-p.settle);
    return{run:r.run,split:r.split,status:'METRICS_ONLY',idle_rpm:idle,drop_rpm:idle-nadir,onset_s:onset?onset.t-r.step:null,return_s:j>=0?c[j].t-r.release:null,idle_spread_rpm:spread(a),tail_spread_rpm:tail.length>=2?spread(tail):null,gaps,jitter,nominal_resolution_s:p.period};
  });
}
