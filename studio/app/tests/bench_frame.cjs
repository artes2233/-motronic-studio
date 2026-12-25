// The bench of the 413 family without the window: the factory program must start, idle, use VANOS and full throttle, cut fuel at the limit and on overrun by itself,
// and the tracker must name exactly the tables the running program read. Usage: node bench_frame.cjs <worker>
const {spawn}=require('child_process'),path=require('path'),fs=require('fs'),assert=require('assert/strict'),{frameRules,activeFrame,trackFrame}=require('../ui/activity.js')
const root=path.join(__dirname,'../../..'),worker=path.resolve(process.argv[2]||path.join(root,'tools/worker12/worker.bin')),blocks=JSON.parse(fs.readFileSync(path.join(__dirname,'../data/blocks.json'))),ok=t=>console.log('PASS',t)
class Ecu{constructor(rom,meter){this.p=spawn(worker,['--rom',rom,'--mask',path.join(root,'firmware/7951/mask.bin'),'--meter',meter.toString(16)]);this.q=[];let b='';this.p.stdout.on('data',d=>{b+=d;let i;while((i=b.indexOf('\n'))>=0){this.q.shift()(b.slice(0,i).trim());b=b.slice(i+1)}})}
 c(x){return new Promise(r=>{this.q.push(r);this.p.stdin.write(x+'\n')})}
 async f(n){const o=Object.fromEntries((await this.c('RUN_SLOTS '+n)).split(' ').slice(1).map(t=>t.split('=')));for(const k in o)if(!['trk','line','out','adc','cmd'].includes(k))o[k]=+o[k];o.flag=(a,b)=>parseInt(o.trk.substr((a-0xAE)*2,2),16)>>b&1;return o}}
;(async()=>{
 for(const id of['413','413_0800','413m3']){
  const k=blocks.find(b=>b.id===id),e=new Ecu(path.join(root,`firmware/blocks/${id}.bin`),k.maps.find(m=>m.id===1000).addr),rules=frameRules('413',id==='413'?i=>i:i=>i<134?i:i+2),maps=k.maps.filter(m=>rules[m.id]&&m.id!==1000),seen=new Set;let right=0,wrong=0,bad={}
  const look=async()=>{const a=activeFrame(trackFrame.reader((await e.f(1)).trk),rules);await e.c('ROM_READS');const f=await e.f(3),b=activeFrame(trackFrame.reader(f.trk),rules);const r=(await e.c('ROM_READS')).split(' ').slice(1).map(x=>x.split('-').map(y=>parseInt(y,16)));if([...a].join()!==[...b].join())return f
   for(const m of maps){const real=r.some(([x,y])=>x<m.addr+m.rows*m.cols&&y>m.addr);if(real)seen.add(m.id);if(real===a.has(m.id))right++;else{wrong++;bad[m.id]=(bad[m.id]||0)+1}}return f}
  const hold=async(pedal,load,t=60)=>{await e.c('SET_PEDAL '+pedal);await e.f(12);await e.c('SET_LOAD '+load);let f;for(let i=0;i<t/4;i++)f=await look();return f}
  await e.f(25);await e.c('START_ENGINE');const st=await e.f(100);assert(st.rpm>600&&st.rpm<1200&&st.resets===0,`${id} start ${st.rpm} resets ${st.resets}`)
  await e.f(200);const idle=await look();assert(Math.abs(idle.rpm-idle.idle_target)<130&&idle.afr>14&&idle.afr<16.6&&idle.flag(0xB6,1)&&!idle.vanos,`${id} idle ${idle.rpm} target ${idle.idle_target} afr ${idle.afr}`)
  const cruise=await hold(25,100);assert(cruise.vanos===1&&cruise.flag(0xE2,2)===cruise.flag(0xE2,3)&&cruise.afr>14&&cruise.afr<15.9&&cruise.resets===0,`${id} cruise ${cruise.rpm} afr ${cruise.afr} vanos ${cruise.vanos}`)
  const wot=await hold(100,240,100);assert(wot.flag(0xB6,0)&&wot.vanos===1&&wot.afr>12.3&&wot.afr<14.4&&wot.rpm>3500,`${id} full throttle ${wot.rpm} afr ${wot.afr}`)
  await e.c('SET_LOAD 0');let top=0,cut=0,off=0;for(let i=0;i<60;i++){const f=await look();if(i>=30)top+=f.rpm/30;cut+=f.ecu_cut;off+=!f.vanos}assert(off>20&&top>6300&&(id==='413m3'||cut>2&&top<6700),`${id} limit ${top} cut ${cut}`) // the M3 cuts above the 6800 of the model
  await e.c('SET_PEDAL 0');const over=await e.f(20);assert(over.ecu_cut===1&&over.afr===0,`${id} overrun`);let f;for(let i=0;i<60;i++)f=await look();assert(!f.ecu_cut&&Math.abs(f.rpm-idle.rpm)<120,`${id} back to idle ${f.rpm}`)
  // an edit of a table changes the mixture: full throttle, VANOS on, all cells +10 %
  const m=k.maps.find(m=>m.title==='Топливо: полный газ, VANOS включён'),hex=(await e.c(`READ_CAL ${m.addr.toString(16)} ${m.rows}`)).slice(4),up=Buffer.from(Buffer.from(hex,'hex').map(x=>Math.round(x*1.1))).toString('hex');assert.equal(await e.c(`WRITE_CAL ${m.addr.toString(16)} ${hex} ${up}`),'WROTE '+up);assert((await e.c(`WRITE_CAL ${m.addr.toString(16)} ${hex} ${up}`)).startsWith('ERR stale'));await hold(25,100);const rich=await hold(100,240,100);assert.equal(rich.vanos,1);assert(Math.abs(wot.afr/rich.afr-1.1)<.025,`${id} edit ${wot.afr} ${rich.afr}`)
  const share=right/(right+wrong)*100;console.log(`     ${id}: idle ${idle.rpm|0}, VANOS on at ${cruise.rpm|0}, full throttle ${wot.afr} and ${rich.afr} after +10 %, at the limit ${top|0}, tracker ${share.toFixed(2)} % of ${right+wrong}`,bad);assert(share>98.5);for(const t of['Топливо: полный газ, VANOS включён','Угол зажигания: полный газ, VANOS включён'])assert(seen.has(k.maps.find(m=>m.title===t).id),t)
  ok(`${id}: starts, idles, VANOS, full throttle, limit, overrun, an edit is felt`);await e.c('SET_FAULT crank 1');const dead=await e.f(150);assert(dead.rpm===0,'no crank sensor');e.p.stdin.end();e.p.kill()}
 process.exit(0)
})().catch(e=>{console.error('FAIL',e.message);process.exit(1)})
