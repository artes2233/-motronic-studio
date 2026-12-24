// Which tables the 7951 code is using right now, decided only from RAM that a Zero Cal R3 client can read over the K-line.
// Every rule is a branch of the factory code. tests/activity.cjs compares them with the tables the running firmware really reads.
const TRACK_BLOCKS=[[0xB6,32],[0x9E,17],[0x4006,2],[0x448F,13],[0x4640,3],[0x465A,2],[0x8C,2],[0x44DE,14],[0x4114,2]]
const trackRam=(()=>{const at=new Map;let o=0;for(const[a,n]of TRACK_BLOCKS)for(let i=0;i<n;i++)at.set(a+i,o++);return{size:o,
  reader:hex=>a=>{const i=at.get(a);if(i===undefined)return null;const t=hex.slice(i*2,i*2+2);return/^[0-9a-f]{2}$/i.test(t)?parseInt(t,16):null}}})()
// Returns null until all the needed cells are known, otherwise a Set of table ids.
function activeMaps(ram){
  const f=(a,b)=>ram(a)>>b&1,w=a=>ram(a)|ram(a+1)<<8
  for(const a of[0xB6,0xB7,0xBB,0xBC,0xBF,0xC5,0xCD,0xD2,0xD4,0x9E,0xA7,0xAB,0x4006,0x448F,0x4498,0x4499,0x449A,0x449B,0x4642,0x465A])if(ram(a)===null)return null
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
    else{add(wot?57:58);if(!wot&&ram(0xCD)<=75&&ram(0xD2)<=100)add(51);if(wot||ram(0xD2)>=52)add(53)}
    if(w(0x4498)&&!wot)add(54,side?50:52)                                   // catalyst heating timer
    if(!f(0xBC,0)){if(idle)add(19,ram(0xAB)>=ram(0x465A)?20:21);else if(w(0x449A))add(16,18);else add(15,17)} // still warming up
    if(ram(0x448F)){if(hot)add(23,24);else add(22)}                         // after-start enrichment weight
  }
  if(idle)add(ram(0x4642)>6?12:11);else add(10,93)
  if(!noTps)add(33,85)
  if(inD)add(83)
  if(!overrun)add(99)
  if(!f(0xA7,6)||ram(0xD4)>181)add(76)
  return on
}
// Not decidable from RAM: 86 depends on a value that exists only inside one calculation; 5, 6, 67, 68 are read once at power-up.
const NOT_TRACKED={86:'По данным K-Line не видно, работает ли эта карта сейчас.',5:'Читается один раз при включении зажигания.',6:'Читается один раз при включении зажигания.',67:'Читается один раз при первом обороте стартера.',68:'Читается один раз при включении зажигания.',7:'Работает только с потенциометром CO, в штатной настройке не используется.'}
if(typeof module!=='undefined')module.exports={activeMaps,trackRam,TRACK_BLOCKS,NOT_TRACKED}
