// The tracker rules against ground truth: the emulator records which tables the running firmware really reads.
// The ECU runs Full Online R7 and the rules see only what came over the wire. Usage: node activity.cjs <worker> [baud] [7951|400|403]
const {spawn}=require('child_process'),path=require('path'),fs=require('fs'),os=require('os'),{activeMaps,trackRam,TRACK_BLOCKS}=require('../ui/activity.js')
const root=path.join(__dirname,'../../..'),FW=path.join(root,'firmware/7951'),worker=process.argv[2]||path.join(root,'tools/worker12/worker.bin'),baud=+process.argv[3]||2400
const id=process.argv[4]||'7951',data=n=>JSON.parse(fs.readFileSync(path.join(__dirname,'../data/'+n)))
const maps=data('blocks.json').find(b=>b.id===id).maps.filter(m=>m.id<=99),kits=data('zerocal.json').filter(k=>k.block===id&&k.baud===baud)
const image=fs.readFileSync(id==='7951'?path.join(FW,'7951.bin'):path.join(root,`firmware/blocks/${id}.bin`)),fits=k=>k.patch.every(([a,old])=>image.subarray(a,a+old.length/2).toString('hex')===old)
for(const[a,,b]of kits.find(fits).patch)Buffer.from(b,'hex').copy(image,a);const rom=path.join(os.tmpdir(),`activity_${id}_${baud}_${process.pid}.bin`);fs.writeFileSync(rom,image)
const at=a=>image[a-0x8000]
class Ecu{
  constructor(){this.p=spawn(worker,['--rom',rom,'--mask',path.join(FW,'mask.bin')]);this.q=[];let b='';this.p.stdout.on('data',d=>{b+=d;let i;while((i=b.indexOf('\n'))>=0){this.q.shift()(b.slice(0,i).trim());b=b.slice(i+1)}})}
  c(x){return new Promise(r=>{this.q.push(r);this.p.stdin.write(x+'\n')})}
  async read(a,n){const f=[82,a&255,a>>8,n];f.push(f.reduce((x,y)=>x^y));const bt=Math.floor(12e7/baud),gap=0
    for(let k=0;k<5;k++){await this.c(`KSEND ${Buffer.from(f).toString('hex')} ${bt} ${gap}`);let got=[];for(let i=0;i<14;i++){const t=(await this.c('RUN_SLOTS 1')).match(/ line=(\w*)/)[1];got.push(...Buffer.from(t,'hex'))
      for(let j=0;j+n+5<=got.length;j++)if(got[j]===0x5b&&got[j+1]===(a&255)&&got[j+2]===a>>8&&got[j+3]===n&&(got.slice(j+1,j+4+n).reduce((x,y)=>x+y)&255)===got[j+4+n])return Buffer.from(got.slice(j+4,j+4+n)).toString('hex')}}throw Error('no reply')}
}
const MAIN=[25,26,27,28,47,55,57,58,88,89,90,91],SKIP=new Set([86,28]) // 28 is also touched as the row after table 27
;(async()=>{
  let win=0,mixed=0,right=0,extra={},miss={},mainOk=0,mainN=0
  const drives=[[-10,0xBF,[]],[20,0xBF,[]],[82,0xBF,[]],[82,0x2F,[]],[95,0xFF,[]],[82,0xBF,['tps']],[82,0xBF,['lambda']]]
  await Promise.all(drives.map(async([T,inp,faults],k)=>{
    let seed=7919*(k+1);const rnd=n=>(seed=seed*48271%2147483647)%n,e=new Ecu();await e.c('MAP_BODIES '+maps.map(m=>`${m.id}:${m.addr.toString(16)}:${(m.addr+m.rows*m.cols).toString(16)}`).join(' '))
    await e.c('SET_COOLANT '+T);await e.c('SET_INPUTS '+inp);await e.c('RUN_SLOTS 20');for(let i=0;i<10;i++){await e.c('KSEND a5 50000 0');await e.c('RUN_SLOTS 2')}await e.c('RUN_SLOTS 8')
    for(const f of faults)await e.c(`SET_FAULT ${f} 1`);await e.c('START_ENGINE')
    let prev=null;const blocks=TRACK_BLOCKS.map(()=>'')
    const snap=async()=>{for(let i=0;i<TRACK_BLOCKS.length;i++)blocks[i]=await e.read(...TRACK_BLOCKS[i]);return activeMaps(trackRam.reader(blocks.join('')),at)}
    for(let i=0;i<70;i++){
      if(i>6&&i%3===0){const p=[0,0,5,12,20,40,70,100][rnd(8)];await e.c('SET_PEDAL '+p);await e.c('SET_LOAD '+(p===0?0:p<20?30:[60,120,180][rnd(3)]));await e.c('RUN_SLOTS 12')}
      const a=await snap();await e.c('MAP_READS');await e.c('RUN_SLOTS 6');const real=new Set((await e.c('MAP_READS')).split(' ').slice(1).map(Number)),b=await snap()
      win++;if([...a].sort().join()!==[...b].sort().join()){mixed++;continue}
      for(const m of maps){if(SKIP.has(m.id))continue;const p=a.has(m.id),q=real.has(m.id);if(p===q)right++;else if(p)extra[m.id]=(extra[m.id]||0)+1;else miss[m.id]=(miss[m.id]||0)+1;if(MAIN.includes(m.id)){mainN++;mainOk+=p===q}}
    }
    await e.c('BYE');e.p.kill()
  }))
  const bad=Object.values(extra).concat(Object.values(miss)).reduce((a,b)=>a+b,0),share=right/(right+bad)*100
  fs.unlinkSync(rom);console.log(`${id}, ${baud} baud: ${win} windows, ${mixed} with a mode change inside; tables right ${share.toFixed(2)}%, main maps ${(mainOk/mainN*100).toFixed(2)}%`,'extra',extra,'missed',miss)
  if(share<99.5||mainOk/mainN<.995||win-mixed<200){console.log('FAIL activity');process.exit(1)}console.log('PASS activity');process.exit(0)
})()
