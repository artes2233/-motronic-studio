type Frame={slot:number;nativeTick?:number;ram:readonly number[];ioEvidence?:unknown}
type View={source:string;run:string|null;done:boolean;frame:Frame|null}
type Receipt={schema?:unknown;source?:unknown;run?:unknown;slot?:unknown;nativeTick?:unknown;nativeHz?:unknown;fuelAddress?:unknown;fuelRaw?:unknown;angleAddress?:unknown;angleRaw?:unknown}
const byte=(n:unknown):n is number=>typeof n==='number'&&Number.isInteger(n)&&n>=0&&n<=255
// End-of-window RAM only; never external driver events.
export function stockVmIo(view:View){
 const f=view.frame,r=f?.ioEvidence as Receipt|null|undefined
 if(view.done||view.source!=='B25_VM'||!view.run||!/^[a-f0-9]{32}$/.test(view.run)||!f||!r||
 r.schema!=='studio-v2-b25-io/v1'||r.source!=='STOCK_B25_VM_RAM'||r.run!==view.run||
 !Number.isSafeInteger(f.slot)||f.slot<0||f.slot>=Math.floor((Number.MAX_SAFE_INTEGER-200)/480000)||
 typeof f.nativeTick!=='number'||!Number.isSafeInteger(f.nativeTick)||
 f.nativeTick<(f.slot+1)*480000||f.nativeTick>=(f.slot+1)*480000+200||
 r.slot!==f.slot||r.nativeHz!==12000000||r.nativeTick!==f.nativeTick||!Array.isArray(f.ram)||f.ram.length!==8||
 !byte(f.ram[3])||!byte(f.ram[4])||!byte(f.ram[5])||r.fuelAddress!==0x44d8||r.angleAddress!==0xae)return null
 const fuelRaw=f.ram[4]+256*f.ram[5],angleRaw=f.ram[3]
 if(r.fuelRaw!==fuelRaw||r.angleRaw!==angleRaw)return null
 return {fuelRaw,angleRaw,angleDegrees:78-.75*angleRaw,nativeTick:f.nativeTick}
}
