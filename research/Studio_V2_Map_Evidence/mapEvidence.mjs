// Internal-only: host must own the pinned process and receipt provenance.
export function createMapEvidenceV1(scope, trusted) {
  const num = (s, max=Number.MAX_SAFE_INTEGER) => {
    if (typeof s !== 'string' || !/^\d+$/.test(s) || s.length>16) throw Error('numeric field');
    const n=Number(s);
    if (!Number.isSafeInteger(n)||n>max) throw Error('numeric range');
    return n;
  };
  const fields=(s,n,k)=>{
    if(typeof s!=='string'||s.length>300)throw Error('line');
    const a=s.split(' ');
    if(a.length!==n||a[0]!==k)throw Error('line shape '+k);
    return a;
  };
  const {run,epoch,worker}=scope;
  if(typeof run!=='string'||!run.length||!Number.isSafeInteger(epoch)||epoch<1||
     !worker||typeof worker!=='object'||typeof trusted?.stockCell!=='function')throw Error('host scope');
  let slot=0, previous=0, steps=0, phase='active';
  const header={schema:'studio-v2-map-evidence/v1',nativeHz:12000000,run,epoch};
  const own=(e,kind)=>{
    if(!e||e.origin!=='PINNED_NATIVE_PIPE'||e.kind!==kind||e.worker!==worker||
       e.run!==run||e.epoch!==epoch)throw Error('wrong evidence origin or scope');
  };
  function frame(e) {
    if(phase!=='active')throw Error('not active');
    own(e,'frame');
    if(!Array.isArray(e.h)||e.h.length>99)throw Error('hit count');
    const a=fields(e.s,15,'S');
    const n=num(a[1]),start=num(a[2]),end=num(a[3]),nextSteps=num(a[4]),rpm=num(a[5],6800000);
    const nominal=(slot+1)*480000;
    if(n!==slot||start!==previous||!Number.isSafeInteger(nominal+200)||end<nominal||
       end>=nominal+200||nextSteps<=steps||num(a[6],99)!==e.h.length)throw Error('bad slot');
    for(const raw of a.slice(7))num(raw,255);
    const ids=new Set();
    const hits=e.h.map(line=>{
      const h=fields(line,7,'H');
      const map=num(h[1],99),count=num(h[2],360000),nativeTick=num(h[3]),pc=num(h[4],65535);
      const address=num(h[5],65535),raw=num(h[6],255);
      if(map<1||!count||ids.has(map)||nativeTick<start||nativeTick>=end||
         slot<25||rpm<40000||address<32768||trusted.stockCell(map,address)!==raw)throw Error('bad stock hit');
      ids.add(map);
      return {map,count,nativeTick,pc,address,raw};
    });
    slot++;previous=end;steps=nextSteps;
    return {...header,kind:'window',semantics:'last-read-per-map-per-slot',
      slot:n,nativeStart:start,nativeEnd:end,hits};
  }
  function stopRequested() {
    if(phase!=='active')throw Error('not active');
    phase='stopping';
  }
  function close(e) {
    if(phase!=='stopping')throw Error('not stopping');
    try {
      own(e,'terminal');
      fields(e.off,3,'OFF');
      if(e.off!=='OFF '+slot+' '+previous||e.exitCode!==0)throw Error('no clean OFF');
      return {...header,kind:'off',nextSlot:slot,nativeTick:previous};
    } finally {phase='ended';}
  }
  function abort(){phase='ended';}
  return Object.freeze({frame,stopRequested,close,abort});
}
