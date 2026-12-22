// Internal headless bridge; use exact pinned serializer and UI reducer.
export function createMapEvidenceTracker(scope, trusted, deps, limit) {
  const key={run:scope.run,epoch:scope.epoch};
  const source=deps.createMapEvidenceV1(scope,trusted);
  const reduce=deps.reduceMapReadTracker;
  let tracker=reduce(deps.createMapReadTracker(limit),{type:'open',scope:key});
  let phase='ACTIVE';
  const requirePhase=p=>{if(phase!==p)throw Error('invalid evidence lifecycle');};
  const clear=()=>{tracker=reduce(tracker,{type:'no-fresh',scope:key});};
  const fail=kind=>{source.abort();clear();phase=kind;};
  return Object.freeze({
    view:()=>({phase,tracker:structuredClone(tracker)}),
    select(map){tracker=reduce(tracker,{type:'select',map});},
    frame(input){
      requirePhase('ACTIVE');
      try {
        const e=source.frame(input);
        const reads=e.hits.map(({nativeTick,...h})=>({...h,...key,tick:nativeTick,
          source:'NATIVE_STOCK_7951_OPERAND'}));
        tracker=reduce(tracker,{type:'frame',window:{...key,startTick:e.nativeStart,
          endTick:e.nativeEnd},reads});
        return e;
      } catch(error){fail('FAULT');throw error;}
    },
    stopRequested(){
      requirePhase('ACTIVE');source.stopRequested();clear();phase='STOPPING';
    },
    close(input){
      requirePhase('STOPPING');
      try {
        const e=source.close(input);
        tracker=reduce(tracker,{type:'off',scope:key});phase='OFF';return e;
      } catch(error){fail('FAULT');throw error;}
    },
    abort(kind){
      if(kind!=='FAULT'&&kind!=='TIMEOUT')throw Error('invalid abort kind');
      if(phase==='ACTIVE'||phase==='STOPPING')fail(kind);
    },
  });
}
