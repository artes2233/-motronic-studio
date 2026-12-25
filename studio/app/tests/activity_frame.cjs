// The tracker rules of the frame programs against ground truth: the owner's virtual ECU says which calibration bytes the running program read.
// Usage: node activity_frame.cjs <folder with vm413 and vm404> . Full throttle is not reached by the 413 model, so its full-throttle rules stay by analogy with 404 and 7951.
const {spawn}=require('child_process'),path=require('path'),fs=require('fs'),{frameRules,activeFrame,trackFrame}=require('../ui/activity.js')
const root=path.join(__dirname,'../../..'),dir=path.resolve(process.argv[2]),blocks=JSON.parse(fs.readFileSync(path.join(__dirname,'../data/blocks.json'))),exe=process.platform==='win32'?'.exe':''
class Vm{constructor(f,rom){this.p=spawn(path.join(dir,f+exe),[rom]);this.q=[];let b='';this.p.stdout.on('data',d=>{b+=d;let i;while((i=b.indexOf('\n'))>=0){this.q.shift()(b.slice(0,i).trim());b=b.slice(i+1)}})}
 c(x){return new Promise(r=>{this.q.push(r);this.p.stdin.write(x+'\n')})}}
async function one(id,seed){
 const k=blocks.find(b=>b.id===id),v4=k.proto.tele==='404',e=new Vm(v4?'vm404':'vm413',path.join(root,`firmware/blocks/${id}.bin`)),S=[]
 let s=7919*(seed+1);const rnd=a=>a[(s=s*48271%2147483647)%a.length],rules=frameRules(k.proto.tele,id==='413'?i=>i:i=>i<134?i:i+2),maps=k.maps.filter(m=>rules[m.id]&&m.id!==1000)
 const snap=async()=>{const h=(await e.c('r ae '+(v4?'40':'64')));return activeFrame(trackFrame.reader(h),rules)}
 const look=async()=>{const a=await snap();await e.c('romclr');await e.c('run 80');const b=await snap(),r=new Set((await e.c('rom')).split(' ').map(x=>parseInt(x,16)));S.push([a,b,new Set(maps.filter(m=>{for(let i=0;i<m.rows*m.cols;i++)if(r.has(m.addr+i))return true}).map(m=>m.id))])}
 await e.c('adc 5 '+[800,512,330,180,150][seed%5]);await e.c('run 500');if(v4)await e.c('w 1630 1c 16');await e.c('rpm 250');for(let i=0;i<3;i++){await e.c('run 200');await look()}
 await e.c('run 700');await e.c('ramp 850 400');await e.c('run '+(seed%2?10000:1000))
 for(let i=0;i<40;i++){const t=rnd([0,0,15,40,100,200,400,600,800,960,1000]);await e.c('adc 2 '+t);await e.c('adc 0 '+(t<50?rnd([60,150,250]):rnd([200,350,500,700,850])));await e.c(`ramp ${rnd([700,850,1000,1500,2200,3000,3800,4500,5500,6300])} 250`);await e.c('run '+rnd([100,400,900,1500]));await look()}
 e.p.stdin.end();e.p.kill();return[S,maps]
}
;(async()=>{let fail=0
 for(const id of['413','413m3','404','404ews','484']){
  let n=0,mixed=0,right=0,bad={};const all=await Promise.all([0,1,2,3].map(s=>one(id,s)))
  for(const[S,maps]of all)for(const[a,b,real]of S){n++;if([...a].join()!==[...b].join()){mixed++;continue}for(const m of maps)if(a.has(m.id)===real.has(m.id))right++;else bad[(a.has(m.id)?'+':'-')+m.id]=(bad[(a.has(m.id)?'+':'-')+m.id]||0)+1}
  const wrong=Object.values(bad).reduce((x,y)=>x+y,0),share=right/(right+wrong)*100;console.log(`${id}: ${n} windows, ${mixed} with a mode change inside, ${all[0][1].length} tables judged, right ${share.toFixed(2)}%`,bad);if(share<99)fail=1}
 console.log(fail?'FAIL':'PASS','tracker rules of the frame programs');process.exit(fail)
})()
