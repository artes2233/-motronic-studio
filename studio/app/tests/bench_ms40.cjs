// The Siemens benches without the window: the factory program must start hot and cold, idle, regulate the mixture (MS40.0 has its oxygen sensor on, the MS40.1 file has it off), use VANOS (MS40.1),
// limit the speed and cut fuel on overrun by itself, live through broken sensors, and the tracker must name the tables the running program read. Usage: node bench_ms40.cjs <worker>
const {spawn}=require('child_process'),path=require('path'),fs=require('fs'),assert=require('assert/strict'),{siemensRules,SIEMENS0,activeSiemens,trackMs40}=require('../ui/activity.js')
const root=path.join(__dirname,'../../..'),worker=path.resolve(process.argv[2]||path.join(root,'tools/worker12/worker.bin')),blocks=JSON.parse(fs.readFileSync(path.join(__dirname,'../data/blocks.json'))),ok=t=>console.log('PASS',t)
class Ecu{constructor(rom){this.p=spawn(worker,['--rom',rom,'--ms40']);this.q=[];let b='';this.p.stdout.on('data',d=>{b+=d;let i;while((i=b.indexOf('\n'))>=0){this.q.shift()(b.slice(0,i).trim());b=b.slice(i+1)}})}
 c(x){return new Promise(r=>{this.q.push(r);this.p.stdin.write(x+'\n')})}
 async f(n){const o=Object.fromEntries((await this.c('RUN_SLOTS '+n)).split(' ').slice(1).map(t=>t.split('=')));for(const k in o)if(!['trk','line','out','adc','cmd'].includes(k))o[k]=+o[k];return this.last=o}
 async peek(a,n=1){return parseInt(Buffer.from((await this.c(`PEEK ${a.toString(16)} ${n}`)).slice(4),'hex').reverse().toString('hex'),16)}
 async change(m,f){const w=m.bits/8,n=m.rows*m.cols*w,a=m.addr.toString(16),was=(await this.c(`READ_CAL ${a} ${n}`)).slice(4),b=Buffer.from(was,'hex');for(let i=0;i<n;i+=w){const v=Math.max(0,Math.min(256**w-1,Math.round(f(b.readUIntLE(i,w)))));b.writeUIntLE(v,i,w)}const now=b.toString('hex');assert.equal(await this.c(`WRITE_CAL ${a} ${was} ${now}`),'WROTE '+now);if(now!==was)assert((await this.c(`WRITE_CAL ${a} ${was} ${now}`)).startsWith('ERR stale'));return()=>this.c(`WRITE_CAL ${a} ${now} ${was}`)}
 /** The brake holds the speed, as on a dyno. */
 async hold(rpm,pedal,t=60){await this.c('SET_PEDAL '+pedal);let i=this.last.brake||0;for(let k=0;k<t;k++){const e=(await this.f(3)).rpm-rpm;i=Math.min(300,Math.max(0,i+e*.02));await this.c(`SET_LOAD ${Math.min(300,Math.max(0,i+e*.25)).toFixed(1)}`)}return this.last}
 close(){this.p.stdin.end();this.p.kill()}}
;(async()=>{
 for(const id of['ms40_0','ms40_1']){
  const k=blocks.find(b=>b.id===id),late=id==='ms40_1',rom=path.join(root,`firmware/blocks/${id}.bin`),by=t=>k.maps.find(m=>m.title===t)||assert.fail(t),fuel=by('Топливо: время впрыска'),limit=by('Отсечка по оборотам')
  const start=async(t=82,before)=>{const e=new Ecu(rom);await e.c('SET_COOLANT '+t);await e.f(5);if(before)await before(e);await e.c('START_ENGINE');await e.f(25);return e}
  for(const t of[-20,20]){const e=await start(t),f=await e.f(975);assert(Math.abs(f.rpm-f.idle_target)<110&&f.afr>12&&f.afr<16&&!f.resets,`${id} at ${t}: ${f.rpm} for ${f.idle_target}, ${f.afr}`);e.close()}
  const e=await start(),idle=await e.f(1000);assert(idle.air_gs*3.6>13&&idle.air_gs*3.6<22&&idle.ecu_fuel_word>3100&&idle.ecu_fuel_word<4100,`${id} idle: ${idle.air_gs*3.6} kg/h, ${idle.ecu_fuel_word} us`) // Equiptech: 14-22 kg/h, 4.1 +- 0.5 ms with the dead time
  assert(Math.abs(idle.rpm-idle.idle_target)<60&&idle.afr>12.8&&idle.afr<15.8&&!idle.vanos&&!idle.resets,`${id} idle ${idle.rpm} for ${idle.idle_target}, ${idle.afr}`)
  assert(idle.ecu_load_ms>90&&idle.ecu_load_ms<140&&Math.abs(idle.ecu_load_ms-idle.air_gs*20/idle.rpm*1000)<4,`${id} load ${idle.ecu_load_ms}`)
  // BMW: 190 Nm and 110 kW from two litres
  const nm=await e.hold(4200,100,80),mid=await e.hold(4700,100),kw=await e.hold(5900,100),P=kw.net*kw.rpm/9549;assert(Math.max(nm.net,mid.net)>180&&Math.max(nm.net,mid.net)<200&&P>104&&P<117&&kw.afr>10.8&&kw.afr<13.2,`${id} ${nm.net} ${mid.net} Nm, ${P} kW, ${kw.afr}`)
  if(late){const v=[];for(const r of[1500,2300,3500,4000,4700])v.push((await e.hold(r,100)).vanos);assert.deepEqual(v,[0,1,1,1,0],'VANOS '+v)
   await e.hold(3000,15);assert.equal(e.last.vanos,1);const back=await e.change(by('VANOS: включать выше этой нагрузки, прогретый мотор'),()=>255);await e.hold(3000,15);assert.equal(e.last.vanos,0);await back()}
  if(!late){await e.hold(3000,30);const v=await e.peek(0x243);assert(Math.abs(v-90)<6,`${id} reads ${v} km/h for 90`)}
  const lean=await e.hold(2500,14,120);if(!late)assert(Math.abs(lean.lambda_afr-14.7)<.5,`${id} regulated ${lean.lambda_afr}`)
  // an edit is felt at once: full throttle, all cells of the fuel map +10 %
  const a=await e.hold(3000,100),undo=await e.change(fuel,x=>x*1.1),b=await e.hold(3000,100,30);assert(Math.abs(a.afr/b.afr-1.1)<.03,`${id} edit ${a.afr} ${b.afr}`);await undo()
  // the same with Full Online inside: the program works on its copy of the maps in RAM
  const kit=JSON.parse(fs.readFileSync(path.join(__dirname,'../data/zerocal.json'))).find(x=>x.block===id&&x.baud===31250),chip=Buffer.from(fs.readFileSync(rom)),file=path.join(require('os').tmpdir(),`zc_${id}_${process.pid}.bin`);for(const[at,,n]of kit.patch)Buffer.from(n,'hex').copy(chip,at);fs.writeFileSync(file,chip);const z=new Ecu(file);await z.f(5);await z.c('START_ENGINE');await z.f(300);const z0=await z.hold(3000,100);await z.change(fuel,x=>x*1.1);const z1=await z.hold(3000,100,30);z.close();fs.rmSync(file,{force:true,maxRetries:30,retryDelay:100});assert(z0.afr>11&&z0.afr<13&&Math.abs(z0.afr/z1.afr-1.1)<.03,`${id} Full Online ${z0.afr} ${z1.afr}`)
  // MS40.1 comes with the oxygen sensor switched off twice: by the variant and by the speed limit; both put right, it holds 14.7
  if(id==='ms40_1'){const on=Buffer.from(fs.readFileSync(rom)),at=path.join(require('os').tmpdir(),`o2_${process.pid}.bin`);on[0xCDA6]=3;on[0xCE80]=13;fs.writeFileSync(at,on);const l=new Ecu(at);await l.c('SET_COOLANT 82');await l.f(5);await l.c('START_ENGINE');for(let k=0;k<3;k++)await l.f(500);const o=await l.hold(3000,20,150);l.close();fs.rmSync(at,{force:true,maxRetries:30,retryDelay:100});const s=await e.hold(3000,20,60);assert(Math.abs(o.afr-14.7)<.4&&s.afr>15.5,`lambda ${o.afr} ${s.afr}`)}
  // limit and overrun
  const peak=async()=>{let top=0;await e.c('SET_LOAD 110');await e.c('SET_PEDAL 100');for(let i=0;i<150;i++)top=Math.max(top,(await e.f(4)).rpm);await e.hold(3000,20);return top},value=Buffer.from((await e.c(`READ_CAL ${limit.addr.toString(16)} 1`)).slice(4),'hex')[0]*32,p0=await peak(),low=await e.change(limit,x=>x-30),p1=await peak();await low();assert(p0-value>0&&p0-value<280&&Math.abs(p0-p1-960)<180,`${id} limit ${value}: ${p0}, ${p1}`)
  // let go from a cruise: both programs cut every time. From full throttle they often do not, that is how they are written
  await e.hold(3500,15);await e.c('SET_LOAD 0');await e.c('SET_PEDAL 0');let cut=0;for(let i=0;i<75;i++)cut+=(await e.f(2)).ecu_cut>0;assert(cut>3,`${id} overrun ${cut}`);await e.f(700);assert(Math.abs(e.last.rpm-idle.idle_target)<90,`${id} back to idle ${e.last.rpm}`);e.close()
  // a stronger injector constant counts from the next ignition; a broken air meter leaves the engine running on the spare map
  const word=async q=>{const e=await start(82,async e=>{await e.change(by('Константа форсунок'),x=>x*q)}),f=(await e.f(8)).ecu_fuel_word;await e.hold(3000,100);const w=e.last.ecu_fuel_word;e.close();return w},r=await word(1.2)/await word(1);assert(Math.abs(r-1.1)<.03,`${id} injectors ${r}`)
  const spare=await start(82,e=>e.c('SET_FAULT maf 1'));await spare.f(600);assert(spare.last.rpm>550&&spare.last.ecu_load_ms===0,`${id} without a meter ${spare.last.rpm}`);spare.close()
  // the tracker against the tables really read
  // read in turns, once in one to eight seconds, whatever the engine does
  const slow=new Set([102,106,207,208,310,314,315,316,509,510,511,517,518,522,524].map(i=>late?i:SIEMENS0[i]).concat(late?[]:522)),spark=late?[204,205,211,212]:[205,211]
  const rules=siemensRules(late),maps=k.maps.filter(m=>rules[m.id]&&!/^Обороты|Задержка|напряжение/.test(m.title)&&!slow.has(m.id));let right=0,wrong=0,bad={},rnd=7919;const pick=a=>a[(rnd=rnd*48271%2147483647)%a.length]
  const idles=t=>trackMs40.reader(t)(late?0xB8:0xB6)>>3&1 // the driving map is read at idle too, then the idle spark takes its place
  for(const t of[20,85]){const e=await start(t);await e.f(300);let i=0
   for(let n=0;n<70;n++){const rpm=pick([900,1500,2200,3000,3800,4500,5500,6300]),pedal=pick([0,0,6,12,20,40,70,100,100]);await e.hold(rpm,pedal,pick([5,12,25]));const A=activeSiemens(trackMs40.reader(e.last.trk),rules,late);await e.c('ROM_READS');const f=await e.f(5),B=activeSiemens(trackMs40.reader(f.trk),rules,late),read=(await e.c('ROM_READS')).split(' ').slice(1).map(x=>x.split('-').map(y=>parseInt(y,16)));if(f.ecu_rpm<300||[...A].join()!==[...B].join())continue
    for(const m of maps){if(idles(f.trk)&&spark.includes(m.id))continue;const real=read.some(([x,y])=>x<m.addr+m.rows*m.cols*m.bits/8&&y>=m.addr);if(real===A.has(m.id))right++;else{wrong++;bad[m.id]=(bad[m.id]||0)+1}}}e.close()}
  const share=right/(right+wrong)*100;assert(share>99,JSON.stringify(bad));ok(`${id}: idle ${idle.rpm|0} for ${idle.idle_target}, ${Math.max(nm.net,mid.net)|0} Nm, ${P|0} kW, limit ${value} held at ${p0|0}, tracker ${share.toFixed(2)} % of ${right+wrong}`)}
 process.exit(0)
})().catch(e=>{console.error('FAIL',e.message);process.exit(1)})
