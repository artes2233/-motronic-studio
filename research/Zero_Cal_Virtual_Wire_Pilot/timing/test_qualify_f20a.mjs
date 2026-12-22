import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'
import {readFileSync} from 'node:fs'
import {check} from './qualify_f20a.mjs'
const hash=b=>createHash('sha256').update(b).digest('hex')
const m={...Object.fromEntries(['rom','mask','worker','boot','tape','peer'].map((k,i)=>[k,String(i+1).repeat(64)])),run:'fixture-only',kind:'SYNTHETIC_FIXTURE',request:[12],reply:[24],expectedValue:24,payloadIndex:0,deadline:50}
const t={meta:{...m,noInjectedState:true,noPhysicalSerial:true,noWriteRequests:true,completeLineCapture:true},events:[
['BOOT_READY',1,{}],['GUEST_RX',11,{start:2,byte:12,byteIndex:0,source:'GUEST_UART_RX',valid:true}],['HOST_WIRE_DONE',12,{start:2,byte:12,byteIndex:0,source:'PEER_WIRE_TX',valid:true}],['GUEST_MEM_READ',13,{address:0x582c,byte:24,source:'GUEST_PROTOCOL_READ_LOAD'}],['PEER_RX',23,{start:14,byte:24,byteIndex:0,source:'PEER_WIRE_RX',valid:true}],['GUEST_WIRE_DONE',24,{start:14,byte:24,byteIndex:0,source:'GUEST_UART_WIRE_TX',valid:true}],['READ_PARSE',25,{kindOfFrame:'READ_REPLY',scopeAddress:0x582c,size:1,value:24,protocolValid:true}],['OFF',51,{clean:true}]].map(([kind,tick,f],seq)=>({kind,tick,seq,run:m.run,...f}))}
const run=(x,expected)=>{const capture=hash(JSON.stringify(x));const got=check({...m,capture},x,capture);assert.equal(got.status,expected);assert.equal(got.exactWireReadProven,false);}
run(t,'FIXTURE_ONLY_PASS')
for(const mutate of [x=>x.events[3].address++,x=>x.events[5].source='REG_WRITE',x=>x.events[1].start++,x=>x.events[6].scopeAddress++,x=>x.events[7].tick=49,x=>x.meta.noInjectedState=false,x=>x.events[5].run='foreign',x=>x.events[6].kindOfFrame='TELEMETRY']){const x=structuredClone(t);mutate(x);run(x,'UNKNOWN_REJECT');}
const x=structuredClone(t);x.events[4].kind='UART_FAULT';x.events[4].overrun=1;run(x,'REJECT_OVERRUN')
console.log('10/10 synthetic; fixture positive is not wire proof')
for(const p of process.argv.slice(2)){const raw=JSON.parse(readFileSync(p,'utf8'));const r=check(null,raw);assert.equal(r.status,'REJECT_OVERRUN');assert.equal(r.exactWireReadProven,false);console.log(p.split('/').at(-1),r.status,(raw.runs??raw.results).length);}
