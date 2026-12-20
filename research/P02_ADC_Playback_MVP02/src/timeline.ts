import { DATA_SHA } from './pin.js';
export type RunId = 'base' | 'aba';
type Request = [tick:number,raw:number,row:number];
type Sample = [tick:number,raw:number,pc:string,command:number,selector:number,row:number];
type Run = {run:RunId,endTick:number,tapeSha:string,adcSha:string,traceSha:string,requests:Request[][],samples:Sample[][]};
type Fixture = {schema:string,sourceSha:string,romSha:string,maskSha:string,runnerSha:string,runs:Record<RunId,Run>};
const upper = <T extends [number,...unknown[]]>(a:T[],t:number):number => {let l=0,r=a.length;while(l<r){let m=l+Math.floor((r-l)/2);if(a[m][0]<=t)l=m+1;else r=m;}return l;};
const check=(b:boolean,m:string)=>{if(!b)throw new Error(m);};
export async function loadVerifiedTimeline(bytes:Uint8Array,runId:RunId){
  check(runId==='base'||runId==='aba','unknown run');check(bytes.byteLength<=2_000_000,'size limit');
  const copy=new Uint8Array(bytes); const hash=Array.from(new Uint8Array(await globalThis.crypto.subtle.digest('SHA-256',copy)),b=>b.toString(16).padStart(2,'0')).join('');
  check(hash===DATA_SHA,'fixture SHA mismatch');
  const f=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(copy)) as Fixture;
  check(f.schema==='motronic-p02-adc-playback-v1','schema');const r=f.runs[runId];check(r.run===runId,'run mismatch');
  const provenance=Object.freeze({runId,sourceSha:f.sourceSha,romSha:f.romSha,maskSha:f.maskSha,runnerSha:f.runnerSha,tapeSha:r.tapeSha,adcSha:r.adcSha,traceSha:r.traceSha,fixtureSha:hash,scope:'ARCHIVED_VM_SAMPLE_START' as const});
  function at(channel:number,tick:number){
    check(Number.isInteger(channel)&&channel>=0&&channel<8,'channel');check(Number.isSafeInteger(tick)&&tick>=0&&tick<=r.endTick,'tick outside run');
    const rr=r.requests[channel],ss=r.samples[channel];const q=rr[upper(rr,tick)-1]; const s=ss[upper(ss,tick)-1];
    const state=!ss.length?'NO_SAMPLE_IN_CAPTURE':!s||s[0]<q[0]?'AWAITING_SAMPLE':s[0]===q[0]?'SAME_TICK_ORDER_UNKNOWN':s[1]===q[1]?'OBSERVED_MATCH':'OBSERVED_MISMATCH';
    const first=ss[upper(ss,q[0])]; // strictly after request; never assume same-tick ordering
    const firstWithin=first&&first[0]<=tick?first:null;
    return {provenance,channel,tick,state,requested:{tick:q[0],raw10:q[1],tapeRow:q[2]},lastSample:s?{tick:s[0],raw10:s[1],pc:s[2],command:s[3],selector:s[4],adcRow:s[5],ageTicks:tick-s[0]}:null,firstSampleAfterRequest:firstWithin?{tick:firstWithin[0],raw10:firstWithin[1],pc:firstWithin[2],adcRow:firstWithin[5],delayTicks:firstWithin[0]-q[0]}:null,applyTick:null,publicationTick:null,consumerTick:null};
  }
  return Object.freeze({provenance,endTick:r.endTick,at,allAt:(tick:number)=>Array.from({length:8},(_,ch)=>at(ch,tick))});
}
