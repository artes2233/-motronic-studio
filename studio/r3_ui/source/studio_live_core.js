/* Exact recorded contract of the unchanged Workbench R3 Live Logger v1. */
(function (global) {
  "use strict";
  const SOURCE="VIRTUAL_DME31_FRESH", CLOCK="R3_MODEL_RESPONSE_TICK", QUALITY="CONFIRMED_COMPLETE_REPLY";
  const SCHEMA="motronic405.r3-live-logger/v1", COUNT=120, MAX_BYTES=262144, T0=20000000, STEP=2000000;
  const PINS=Object.freeze({
    matrix_sha256:"b23f7b7919959330cc9d405a494cbde6deb833bc4cdbed1756d0b7a12882528a",
    r3_bridge_sha256:"018cd09359277cfc18ad6c99873430b4a075f8bc04c14eed090e2c4e916d9aa7",
    model_host_source_sha256:"e207798d99fc1e13588d67573ec08ef3b211e23665013b5ba96fb96c45b8520d",
    rom_sha256:"57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822",
    mask_sha256:"5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8",
    prg_sha256:"e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b"
  });
  const ORDER=Object.freeze(["STATUS_MOTORDREHZAHL","STATUS_MOTORTEMPERATUR","STATUS_AN_LUFTTEMPERATUR","STATUS_LMM_VOLT",
    "STATUS_DKP_VOLT","STATUS_UBATT","STATUS_ZUENDWINKEL","STATUS_L_SONDE"]);
  const UNITS=Object.freeze(["1/min","Grad C","Grad C","V","V","V","Grad KW","V"]);
  const FIELDS=Object.freeze(["epoch","slot","sequence","job","request_tick","response_tick","raw","raw_encoding","diagnostic_display","diagnostic_unit"]);
  const HEAD=Object.freeze(["run_id","source_kind","clock","quality",...FIELDS]);
  const outputNumber=/^-?(?:0|[1-9][0-9]{0,7})(?:\.[0-9]{1,10})?(?:E[+-][0-9]{1,2})?$/;
  const sha=/^[0-9a-f]{64}$/;
  const validRun=/^[0-9a-f]{32}$/;
  const integer=(x)=>Number.isSafeInteger(x);
  function need(v,code){ if (!v) throw new Error(code); }
  const object=(x)=>x!==null&&typeof x==="object"&&!Array.isArray(x);
  function plainPoint(p,n,lastResponse) {
    const i=n%8, raw8=(i===0||i===6);
    need(object(p)&&n<COUNT&&p.epoch===1&&p.slot===n&&p.sequence===2*n+3&&p.job===ORDER[i],"ORDER");
    need(p.request_tick===T0+STEP*n&&integer(p.response_tick)&&p.response_tick>p.request_tick&&
      p.response_tick<p.request_tick+STEP&&lastResponse<p.request_tick,"CLOCK");
    need(integer(p.raw)&&p.raw>=0&&p.raw<(raw8?256:1024)&&p.raw_encoding===(raw8?"RAW8":"RAW10"),"RAW");
    need(typeof p.diagnostic_display==="string"&&outputNumber.test(p.diagnostic_display)&&Number.isFinite(Number(p.diagnostic_display))&&
      p.diagnostic_unit===UNITS[i],"DISPLAY");
    if(i===0)need(Number(p.diagnostic_display)===p.raw*40,"RPM_PRG");
    if(i===7)need(Math.abs(Number(p.diagnostic_display)*100000-p.raw*125)<0.000001,"LAMBDA_PRG");
    return Object.freeze(Object.fromEntries(FIELDS.map(k=>[k,p[k]])));
  }
  function Stream(){
    this.prefix="";this.start=null;this.end=null;this.points=[];this.seq=0;this.stamp=-1;this.lastResponse=-1;
  }
  Stream.prototype.accept=function(e){
    need(!this.end&&object(e)&&e.schema===SCHEMA&&e.source_kind===SOURCE&&e.clock===CLOCK&&
      e.event_seq===this.seq&&integer(e.host_elapsed_ns)&&e.host_elapsed_ns>=0&&e.host_elapsed_ns>=this.stamp,"EVENT_ID");
    need(typeof e.run_id==="string"&&validRun.test(e.run_id),"RUN_ID");
    if (this.seq===0){
      need(e.event==="STARTING"&&e.wake_kind==="SYNTHETIC_VIRTUAL_TAPE"&&e.scenario==="demo"&&ORDER.includes(e.selected_job)&&
        typeof e.test_refusal==="boolean"&&Object.keys(PINS).every(k=>e[k]===PINS[k]),"START_PROFILE");
      this.start=Object.freeze({run_id:e.run_id,test_refusal:e.test_refusal,selected_job:e.selected_job});
    } else {
      need(e.run_id===this.start.run_id,"MIXED_RUN");
      if(e.event==="POINT"){
        need(e.quality===QUALITY&&e.native_worker_alive===true,"INCOMPLETE_POINT");
        const p=plainPoint(e.point,this.points.length,this.lastResponse);
        this.points.push(p);this.lastResponse=p.response_tick;
      } else if(e.event==="CLOSED") {
        need(!this.start.test_refusal&&this.points.length===COUNT&&e.csv_rows===COUNT&&
          e.native_exit_code===0&&integer(e.native_close_tick)&&e.native_close_tick>this.lastResponse&&
          typeof e.csv_sha256==="string"&&sha.test(e.csv_sha256),"CLOSE");
        this.end=Object.freeze({event:e.event,csv_sha256:e.csv_sha256,native_close_tick:e.native_close_tick});
      } else if(e.event==="UNKNOWN") {
        need(e.confirmed_prefix===this.points.length&&e.csv_available===false&&e.native_close_tick===null&&
          typeof e.reason==="string"&&/^[A-Z0-9_]{1,80}$/.test(e.reason),"UNKNOWN_FORMAT");
        this.end=Object.freeze({event:e.event,reason:e.reason});
      } else need(false,"EVENT_TYPE");
    }
    this.seq++;this.stamp=e.host_elapsed_ns;
  };
  Stream.prototype.read=function(s){
    need(typeof s==="string"&&s.length<=MAX_BYTES&&s.startsWith(this.prefix),"APPEND_ONLY");
    const last=s.lastIndexOf("\n");
    if(last+1<this.prefix.length)need(false,"TRUNCATED");
    if(last<0||last+1===this.prefix.length)return 0;
    const chunk=s.slice(this.prefix.length,last);
    const lines=chunk.split("\n");
    need(lines.length<=COUNT+2,"TOO_MANY_LINES");
    const before=this.points.length;
    // Staging an entire read avoids rendering partially accepted or transient status.
    const prior={start:this.start,end:this.end,l:this.points.length,seq:this.seq,stamp:this.stamp,lastResponse:this.lastResponse};
    try{
      for(const line of lines){
        need(line.length>0&&line.length<=4096&&!line.includes("\r"),"LINE");
        this.accept(JSON.parse(line));
      }
    }catch(e){
      this.start=prior.start;this.end=prior.end;this.points.length=prior.l;
      this.seq=prior.seq;this.stamp=prior.stamp;this.lastResponse=prior.lastResponse;throw e;
    }
    this.prefix=s.slice(0,last+1);
    return this.points.length-before;
  };
  Stream.prototype.csv=function(){
    need(this.end&&this.end.event==="CLOSED"&&this.points.length===COUNT,"CSV_NOT_READY");
    const lines=this.points.map(p=>[this.start.run_id,SOURCE,CLOCK,QUALITY,...FIELDS.map(k=>p[k])].join(","));
    return HEAD.join(",")+"\n"+lines.join("\n")+"\n";
  };
  const api=Object.freeze({Stream,MAX_BYTES,T0,STEP,COUNT,ORDER});
  if(typeof module==="object"&&module.exports){module.exports=api;return;}
  global.MotronicLiveR3Parser=api;
})(globalThis);
