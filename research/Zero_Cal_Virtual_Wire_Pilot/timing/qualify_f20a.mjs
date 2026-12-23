// Qualify one read-only F20A virtual wire receipt; never opens a transport.
export function check(man, raw, captureSha) {
 const n=x=>Number.isSafeInteger(x)&&x>=0, B=x=>n(x)&&x<256;
 const sha=x=>typeof x==='string'&&/^[0-9a-f]{64}$/.test(x);
 const eq=(x,y)=>x.length===y.length&&x.every((v,i)=>v===y[i]);
 const result=(status,reason)=>({status,reason,exactWireReadProven:status==='WIRE_F20A_ONE_BYTE_READ',testedAddress:0x582c,writeProven:false});
 const fail=r=>result('UNKNOWN_REJECT',r);
 if(!raw||typeof raw!=='object')return fail('INVALID');
 const legacy=raw.runs??raw.results;
 if(Array.isArray(legacy)){
   const faults=legacy.map(x=>[...Object.values(x?.events??{}).flat(),...(Array.isArray(x?.terminal)?x.terminal:[])].find(v=>typeof v==='string'&&/^VM_FAULT\b.*\boverruns=[1-9][0-9]*\b/.test(v)));
   return faults.length&&faults.every(Boolean)?result('REJECT_OVERRUN','archival receipt only'):fail('ARCHIVAL_SUMMARY_CANNOT_PROVE_WIRE');
 }
 if(!man||!raw.meta||!Array.isArray(raw.events))return fail('NO_RAW_TRACE');
 const pins=['rom','mask','worker','boot','tape','peer'];
 if(!sha(captureSha)||man.capture!==captureSha||pins.some(k=>!sha(man[k])||man[k]!==raw.meta[k])
 ||typeof man.run!=='string'||!man.run||man.run!==raw.meta.run
 ||!['RAW_ORDINARY_VIRTUAL','SYNTHETIC_FIXTURE'].includes(man.kind)||man.kind!==raw.meta.kind
 ||!n(man.deadline)||!B(man.expectedValue)||!Array.isArray(man.request)||!man.request.length||!man.request.every(B)
 ||!Array.isArray(man.reply)||!man.reply.length||!man.reply.every(B)||!n(man.payloadIndex)||man.reply[man.payloadIndex]!==man.expectedValue
 ||raw.meta.noInjectedState!==true||raw.meta.noPhysicalSerial!==true||raw.meta.noWriteRequests!==true
 ||raw.meta.completeLineCapture!==true)return fail('BAD_SCOPE_OR_PINS');
 const seen=Object.create(null);
 const kinds=['BOOT_READY','HOST_WIRE_DONE','GUEST_RX','GUEST_MEM_READ','GUEST_WIRE_DONE','PEER_RX','READ_PARSE','OFF'];
 for(let i=0;i<raw.events.length;i++){
  const e=raw.events[i],p=raw.events[i-1];
  if(e?.run!==man.run||!n(e?.tick)||e?.seq!==i||p&&e.tick<p.tick||seen.OFF)return fail('TRACE_ORDER');
  if(e.kind==='UART_FAULT')return result(e.overrun>0?'REJECT_OVERRUN':'REJECT_UART_FAULT','event trace');
  if(!kinds.includes(e.kind))return fail('UNEXPECTED_EVENT');
  (seen[e.kind]??=[]).push(e);
 }
 const single=k=>seen[k]?.length===1?seen[k][0]:null;
 const boot=single('BOOT_READY'),rd=single('GUEST_MEM_READ'),parsed=single('READ_PARSE'),end=single('OFF');
 if(!boot||!end||end.clean!==true||end.tick<man.deadline||!parsed||!rd)return fail('MISSING_BOOT_READ_REPLY_OR_TERMINAL');
 const host=seen.HOST_WIRE_DONE??[],rx=seen.GUEST_RX??[],wire=seen.GUEST_WIRE_DONE??[],peer=seen.PEER_RX??[];
 const pairs=(tx,r,w,from,to)=>eq(tx.map(e=>e.byte),w)&&eq(r.map(e=>e.byte),w)
 &&tx.every((x,i)=>{const y=r[i];return x.source===from&&y.source===to&&x.valid===true&&y.valid===true
 &&x.byteIndex===i&&y.byteIndex===i&&n(x.start)&&x.start<x.tick&&x.start===y.start
 &&y.tick>=x.start&&y.tick<=x.tick&&y.seq!==x.seq&&(i===0||x.start>=tx[i-1].tick);});
 if(!pairs(host,rx,man.request,'PEER_WIRE_TX','GUEST_UART_RX')||!pairs(wire,peer,man.reply,'GUEST_UART_WIRE_TX','PEER_WIRE_RX')
 ||host.some(x=>x.seq<=boot.seq||x.start<boot.tick)
 ||rd.seq<=Math.max(host.at(-1).seq,rx.at(-1).seq)||wire[0].seq<=rd.seq||wire[0].start<rd.tick
 ||parsed.seq<=Math.max(wire.at(-1).seq,peer.at(-1).seq)||parsed.tick>man.deadline
 ||rd.address!==0x582c||rd.byte!==man.expectedValue||rd.source!=='GUEST_PROTOCOL_READ_LOAD'
 ||parsed.kindOfFrame!=='READ_REPLY'||parsed.scopeAddress!==0x582c||parsed.size!==1
 ||parsed.value!==man.expectedValue||parsed.protocolValid!==true)return fail('MISSING_CAUSAL_MAP_WIRE_EVIDENCE');
 return result(man.kind==='SYNTHETIC_FIXTURE'?'FIXTURE_ONLY_PASS':'WIRE_F20A_ONE_BYTE_READ','one request/reply, no writes');
}
