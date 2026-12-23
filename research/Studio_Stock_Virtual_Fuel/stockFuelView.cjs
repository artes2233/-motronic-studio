function createStockFuelView(){
  const RUN=/^[a-f0-9]{32}$/;
  const tick=x=>Number.isSafeInteger(x)&&x>=0;
  const oct=x=>tick(x)&&x<=255;
  const word=x=>tick(x)&&x<=65535;
  const source='STOCK_B25_NATIVE';
  let slot=null,pending=null,result=null,last=null;
  const retired=new Set();
  function base(x){return x&&typeof x==='object'&&typeof x.run==='string'&&RUN.test(x.run)&&tick(x.epoch)&&x.epoch>0&&tick(x.slot);}
  function same(a,b){return base(b)&&b.run===a.run&&b.epoch===a.epoch&&b.slot===a.slot;}
  const miss=status=>({status,value:null,tick:null});
  const val=(value,tick,kind)=>({status:'FRESH',value,tick,kind});
  function snapshot(){return result?JSON.parse(JSON.stringify(result)):{status:slot?'PENDING':'OFF',run:slot?.run??null,epoch:slot?.epoch??null,slot:slot?.slot??null,word44D8:miss('UNAVAILABLE'),byte4649:miss('UNAVAILABLE'),receiver6040:miss('UNAVAILABLE')};}
  function off(){slot=null;pending=null;result=null;return snapshot();}
  function start(x){
    if(!base(x)||!tick(x.start)||!tick(x.end)||x.start>=x.end)return off();
    if(retired.has(x.run))return off();
    if(last&&x.run===last.run&&(x.epoch<last.epoch||(x.epoch===last.epoch&&(x.slot<=last.slot||x.start<last.end))))return off();
    if(last&&x.run!==last.run){if(retired.size>=4096)return off();retired.add(last.run);}

    slot=last={run:x.run,epoch:x.epoch,slot:x.slot,start:x.start,end:x.end};pending=Object.create(null);result=null;
    return snapshot();
  }
  function observe(kind,x){
    if(!slot||!pending||!same(slot,x)||x.source!==source||!tick(x.tick)||x.tick<slot.start||x.tick>=slot.end)return false;
    if(!['word44D8','byte4649','receiver6040'].includes(kind))return false;
    if(Object.hasOwn(pending,kind)){pending[kind]=null;return false;}
    if(kind==='word44D8') {
      pending[kind]=x.address===0x44d8&&x.kind==='GUEST_W16'&&word(x.raw)?{tick:x.tick,raw:x.raw}:null;
    } else if(kind==='byte4649') {
      pending[kind]=x.address===0x4649&&x.kind==='GUEST_OPERAND_U8'&&oct(x.raw)?{tick:x.tick,raw:x.raw}:null;
    } else {
      const valid=x.address===0x6040&&x.kind==='BOARD_WORKING_5'&&Array.isArray(x.bytes)&&x.bytes.length===5&&Array.from(x.bytes).every(oct)&&tick(x.ackTick)&&x.ackTick>x.tick&&x.ackTick<slot.end&&x.complete===true&&x.ackVerified===true;
      pending[kind]=valid?{tick:x.tick,ackTick:x.ackTick,bytes:[...x.bytes]}:null;
    }
    return pending[kind]!==null;
  }
  function finish(x){
    if(!slot||!pending||!same(slot,x)||x.source!==source||x.end!==slot.end)return off();
    const w=pending.word44D8,b=pending.byte4649,f=pending.receiver6040;
    const raw=f?f.bytes[3]+256*f.bytes[4]:null;
    result={status:'CURRENT',run:slot.run,epoch:slot.epoch,slot:slot.slot,
       word44D8:w?val(w.raw,w.tick,'GUEST_W16_RAW'):miss('NO_FRESH_WORD'),
       byte4649:b?val(b.raw,b.tick,'GUEST_RAW8'):miss('NO_FRESH_BYTE'),
       receiver6040:!f?miss('NO_FRESH_ACK'):{...val(raw,f.ackTick,'VIRTUAL_BOARD_ACK_WORD_RAW'),frameTick:f.tick,bytes:f.bytes,wordMatch:!w||w.tick>f.tick?'NO_ORDERED_WORD':w.raw===raw?'SAME_WINDOW_VALUE_MATCH':'DIFFERENT_VALUE'}
    };
    pending=null;
    return snapshot();
  }
  return {start,observe,finish,snapshot,off};
}
if(typeof module!=='undefined')module.exports={createStockFuelView};
