// Which tables the code (7951, 403, 400) is using right now, decided only from RAM that a Full Online client can read over the K-line.
// Every rule is a branch of the factory code. tests/activity.cjs compares them with the tables the running firmware really reads.
const TRACK_BLOCKS=[[0xB6,32],[0x9E,17],[0x4006,2],[0x448F,13],[0x4640,3],[0x465A,2],[0x8C,2],[0x44DE,14],[0x4114,6]]
// 413, 404, 484, 506: registers AE..ED, speed, air flow. MS40: telemetry, kept at 0x10000, and its flags B0..CF.
const TRACK_FRAME=[[0xAE,32],[0xCE,32],[0x14CC,2],[0x8A,2]],TRACK_MS40=[[0x10000,24],[0xB0,32]]
const trackMaker=blocks=>{const at=new Map;let o=0;for(const[a,n]of blocks)for(let i=0;i<n;i++)at.set(a+i,o++);return{size:o,
  reader:hex=>a=>{const i=at.get(a);if(i===undefined)return null;const t=hex.slice(i*2,i*2+2);return/^[0-9a-f]{2}$/i.test(t)?parseInt(t,16):null}}}
const trackRam=trackMaker(TRACK_BLOCKS),trackFrame=trackMaker(TRACK_FRAME),trackMs40=trackMaker(TRACK_MS40)
// Returns null until all the needed cells are known, otherwise a Set of table ids.
// at: a byte of the calibration by its ECU address; the switching points differ between calibrations.
const STOCK_AT=a=>({0xEA49:75,0xEA4A:100,0xEA4B:52,0xEA62:6})[a]
/** The fast mode of the factory program brings eight cells, not the whole picture. Its flags are enough for the main tables; `only` names the ones that can be judged, about the others nothing is said. */
function fewMaps(ram){
  const b=ram(0xB6);if(b===null||ram(0xCD)===null||ram(0xD2)===null)return null
  const wot=b&1,idle=b>>1&1,on=new Set([1,100,wot?61:60]);if(!(b>>2&1))[69,idle?25:wot?26:27,wot?65:64,idle?55:wot?57:58].forEach(i=>on.add(i))
  on.only=new Set([1,100,60,61,69,25,26,27,64,65,55,57,58]);return on
}
function activeMaps(ram,at=STOCK_AT){
  const f=(a,b)=>ram(a)>>b&1,w=a=>ram(a)|ram(a+1)<<8
  for(const a of[0xB6,0xB7,0xBB,0xBC,0xBF,0xC5,0xCD,0xD2,0xD4,0x9E,0xA7,0xAB,0x4006,0x448F,0x4498,0x4499,0x449A,0x449B,0x4642,0x465A])if(ram(a)===null)return fewMaps(ram)
  const on=new Set([1,100]),add=(...x)=>x.forEach(i=>on.add(i))
  if(f(0xB7,5))return on                                                    // the engine is not turning
  const idle=f(0xB6,1),wot=f(0xB6,0),start=f(0xB6,2),overrun=f(0xC5,1),hot=f(0xBF,0),inD=f(0x9E,4),noTps=f(0x4006,0)
  add(2,8,9,13,14,34,35,36,37,38,39,40,41,42,43,44,45,46,59,62,66,70,71,72,73,74,75,84,94,95,96,97,98)
  add(wot?61:60)
  if(start){
    add(3,4,47,48,63,81,82,hot?31:28);if(!noTps)add(87,90)
    if(f(0xBF,6))add(30,hot?32:29)
  }else{
    add(69,idle?25:wot?26:27,overrun?80:79,wot?65:64)
    if(!noTps)add(92,inD?(f(0x9E,6)?89:88):91)
    if(f(0xBC,2))add(inD?78:77)                                             // compressor request
    const side=idle||overrun||f(0xB7,3)
    if(side){add(55);if(!wot)add(49);if(f(0xBB,4))add(56)}
    else{add(wot?57:58);if(!wot&&ram(0xCD)<=at(0xEA49)&&ram(0xD2)<=at(0xEA4A))add(51);if(wot||ram(0xD2)>=at(0xEA4B))add(53)}
    if(w(0x4498)&&!wot)add(54,side?50:52)                                   // catalyst heating timer
    if(!f(0xBC,0)){if(idle)add(19,ram(0xAB)>=ram(0x465A)?20:21);else if(w(0x449A))add(16,18);else add(15,17)} // still warming up
    if(ram(0x448F)){if(hot)add(23,24);else add(22)}                         // after-start enrichment weight
  }
  if(idle)add(ram(0x4642)>at(0xEA62)?12:11);else add(10,93)
  if(!noTps)add(33,85)
  if(inD)add(83)
  if(!overrun)add(99)
  if(!f(0xA7,6)||ram(0xD4)>181)add(76)
  return on
}
// The same for the frame programs. Flags of B6: 0 full throttle, 1 closed throttle, 2 cranking, 3 overrun; VANOS is on when bits 2 and 3 of E2 are equal.
// Found by letting the owner's virtual ECUs run and comparing flags with the tables really read; tests/activity_frame.cjs repeats that.
// A table without a rule (gearbox, compressor, catalyst heating) is not shown as working or idle: see frameRules.
/** Table numbers of the 413 in the catalogue of a relative: the late one and the M3 have one table more. */
const frameShift=id=>/^413(_609|_177)?$/.test(id)?i=>i:i=>i<134?i:i+2
function frameRules(tele,shift){ // table id -> condition
  const R={},put=(ids,c)=>ids.forEach(i=>R[i]=c),run=s=>!s.start
  if(tele==='404'){
    put([8,12,20,22,30,32,34,36,82,84,86,88,90,92,94,96,98,100,102,128,132,136,140,142,144,146,148,152,154,156,158,178,180],()=>true)
    put([4,14,16,68,104,106,124,174,176,184,190,254],s=>s.start)
    put([58],s=>run(s)&&s.idle);put([62],s=>run(s)&&!s.idle&&!s.wot);put([60,10,134],s=>s.wot);put([130],s=>!s.wot);put([6],s=>run(s)&&!s.wot)
    put([112,108,114],s=>run(s)&&s.side);put([126,118],s=>run(s)&&!s.side&&!s.wot);put([116],s=>run(s)&&!s.side&&s.wot)
    put([24,138],s=>!s.idle);put([26],s=>s.idle);put([166],s=>run(s)&&!s.coast);put([168],s=>s.coast);put([252],s=>!s.coast)
  }else{
    const p=(ids,c)=>put(ids.map(shift),c)
    p([6,16,18,38,40,48,50,52,118,120,122,124,126,128,130,132,134,136,138,174,180,182,184,188,190,192,194,196,202,204,206,208,210,234,236,254],()=>true)
    p([4,20,22,104,140,142,166,228,230,242,248,294],s=>s.start)
    p([92],s=>run(s)&&s.idle);p([98],s=>run(s)&&!s.idle&&!s.wot&&!s.vanos);p([100],s=>run(s)&&!s.idle&&!s.wot&&s.vanos);p([94],s=>run(s)&&s.wot&&!s.vanos);p([96],s=>run(s)&&s.wot&&s.vanos)
    p([150,144],s=>run(s)&&s.side);p([168],s=>run(s)&&!s.side&&!s.wot&&!s.vanos);p([170],s=>run(s)&&!s.side&&!s.wot&&s.vanos);p([154],s=>run(s)&&!s.side&&s.wot&&!s.vanos);p([156],s=>run(s)&&!s.side&&s.wot&&s.vanos)
    p([8],s=>run(s)&&!s.wot&&!s.vanos);p([10],s=>run(s)&&!s.wot&&s.vanos);p([12],s=>run(s)&&s.wot&&!s.vanos);p([14],s=>run(s)&&s.wot&&s.vanos)
    p([42,186],s=>!s.idle);p([44],s=>s.idle);p([200],run);p([176],s=>!s.wot);p([178],s=>s.wot);p([222],s=>run(s)&&!s.coast);p([224],s=>s.coast);p([292],s=>!s.coast) // bit 3 of B6 also stands at the speed limit; C7 tells the reasons apart
  }
  R[1000]=()=>true;return R
}
/** Siemens. The numbers are those of MS40.1; SIEMENS0 gives the same table of MS40.0, whose flags stand two bytes lower.
 B8: 7 cranking, 2 full throttle, 3 idle regulation, 5 warming up, 6 the first moments after the start. B9: 7 opening, 6 closing, 5 trailing throttle, 2 no fuel, 1 spark after the start.
 BB: 5 the time after the start, 3 its beginning for the air. C4.6 the gearbox asks for less spark. C9.2 the camshaft is early. */
const SIEMENS0={102:101,103:0,104:102,105:103,106:517,107:104,109:106,110:107,200:201,201:202,202:203,203:204,204:0,205:205,206:206,207:207,208:208,211:0,212:211,301:0,302:200,305:301,306:302,307:303,308:304,309:305,310:0,311:306,312:307,313:308,314:0,315:309,316:310,317:311,319:313,328:320,330:0,
  400:400,402:402,403:403,404:404,405:405,406:406,409:409,410:0,500:500,501:501,502:502,505:505,509:509,510:510,511:511,518:519,514:514,515:515,516:516,517:518,519:520,521:522,522:523,523:524,524:0,600:600,601:601,602:602,800:801,801:5}
function siemensRules(late){
  const R={},put=(ids,c)=>ids.forEach(i=>{const k=late?i:SIEMENS0[i];if(k||i===k)R[k]=c}),run=s=>!s.start
  put([102,104,105,106,107,109,110,517],()=>true);put([200],s=>s.first);put([201],s=>!s.first)
  put([202],run);put([203],s=>s.wot);put([204],s=>run(s)&&!s.idle&&s.vanos);put([205],s=>run(s)&&!s.idle&&!(late&&s.vanos));put([208,211,212],s=>run(s)&&!s.idle);put([301],s=>run(s)&&s.vanos);put([302],s=>run(s)&&!s.vanos&&(late||!s.opening));if(!late)R[300]=s=>run(s)&&s.opening
  put([521,522,523,524,519,514,515,516],s=>run(s)&&s.idle);put([305],s=>run(s)&&!s.closing&&!s.back&&(!late||!s.idle&&!s.over));put([306],s=>run(s)&&s.closing)
  put([307,308,311,328],s=>run(s)&&s.opening);put([309,312,330],s=>s.closing);put([313],s=>s.fresh&&s.warm);put([314],s=>s.fresh&&s.idle&&s.warm);put([315],s=>s.fresh&&(!s.idle||!late)&&s.warm);put([316,317],s=>!s.fresh&&s.warm);put([310],s=>s.fresh)
  put([319],s=>s.cut);put([206,207],s=>run(s)&&s.late);put([400,403,405,406,409,410],s=>s.start);put([402,404],s=>s.after);put([600,601,602],s=>s.shift);put([800,801],run)
  for(const[ids,d,a]of[[[505,518],0,0],[[501,510],1,0],[[502,511],0,1],[[500,509],1,1]])put(ids,s=>s.gear===d&&s.ac===a)
  return R
}
function activeSiemens(ram,rules,late){
  const o=late?0:-2,b=ram(0xB8+o),e=ram(0xB9+o),f=ram(0xBB+o),g=ram(late?0xC4:0xC0),c=ram(0xC9),i=late?ram(0xB1):0;if(b===null||c===null||e===null||f===null||g===null)return null
  const s={start:b>>7&1,wot:b>>2&1,idle:b>>3&1,warm:b>>5&1,after:b>>6&1,opening:e>>7&1,closing:e>>6&1,over:e>>5&1,back:e>>3&3,cut:e>>2&1,late:e>>1&1,fresh:f>>5&1,first:f>>3&1,shift:g>>6&1,vanos:late?c>>2&1:0,gear:i>>4&1,ac:i>>2&1}
  return new Set(Object.keys(rules).map(Number).filter(i=>rules[i](s)))
}
function activeFrame(ram,rules){
  const a=ram(0xB6),b=ram(0xB7),e=ram(0xE2),c=ram(0xC7);if(a===null)return null
  const state=(b,c,e)=>({wot:a&1,idle:a>>1&1,start:a>>2&1,over:a>>3&1,coast:c>>1&1,side:a>>1&1||b>>3&1,vanos:(e>>2&1)===(e>>3&1)}),ids=Object.keys(rules).map(Number),on=s=>new Set(ids.filter(i=>rules[i](s)))
  if(b!==null&&c!==null&&e!==null)return on(state(b,c,e))
  // the fast mode brings only B6 and, with VANOS, E2: a table is judged when the unknown flags would not change the answer
  const all=[];for(const x of b===null?[0,8]:[b])for(const y of c===null?[0,2]:[c])for(const z of e===null?[0,4]:[e])all.push(on(state(x,y,z)))
  const sure=new Set(all[0]);for(const i of all[0])if(!all.every(q=>q.has(i)))sure.delete(i);sure.only=new Set(ids.filter(i=>all.every(q=>q.has(i)===all[0].has(i))));return sure
}
// Not decidable from RAM: 86 depends on a value that exists only inside one calculation; 5, 6, 67, 68 are read once at power-up.
const NOT_TRACKED={86:'По данным K-Line не видно, работает ли эта карта сейчас.',5:'Читается один раз при включении зажигания.',6:'Читается один раз при включении зажигания.',67:'Читается один раз при первом обороте стартера.',68:'Читается один раз при включении зажигания.',7:'Работает только с потенциометром CO, в штатной настройке не используется.'}
if(typeof module!=='undefined')module.exports={fewMaps,frameShift,siemensRules,SIEMENS0,activeSiemens,trackMs40,frameRules,activeFrame,trackFrame,TRACK_FRAME,activeMaps,trackRam,TRACK_BLOCKS,NOT_TRACKED}
