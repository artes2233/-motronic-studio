// Pure offline regression for injector-opening table correction. No worker, serial,
// firmware write, browser, server, or calibration transport is used.
const fs=require('node:fs'), path=require('node:path'), vm=require('node:vm'), assert=require('node:assert/strict')
const src=fs.readFileSync(path.join(__dirname,'../ui/analyze.js'),'utf8')
function run(raw,values,o,family='404'){
  const none=()=>new Proxy(function(){},{get:(t,k)=>k==='children'?[]:k===Symbol.toPrimitive?()=>'':k===Symbol.iterator?function*(){}:none(),set:()=>true,apply:()=>none(),construct:()=>none()})
  const m={id:22,title:'Время открытия форсунок',bits:8,rows:raw.length,cols:1,axes:[{raw}]}
  const c={maps:[m],cal:values,rd:(d,m,i)=>d[i],state:{file:{block:{family}}},store:{get:(k,d)=>d,set(){}},ms41:()=>false,mass:()=>false,old17:()=>false,window:{},document:none(),$:none,el:none,fit:none(),journal:none(),dock:none(),act:f=>f,requestAnimationFrame(){}}
  try{vm.runInNewContext(src,c)}catch(e){if(!c.window.analyse)throw e}
  const plan=c.window.analyse.openPlan(o);return plan.length?Array.from(plan[0].next):values.slice()
}
const axis=[117,147,176,206,235],base=[147,97,69,39,21] // exact 404 SW8512 calibration axis and RAW table
const volts=axis.map(x=>x*.0681)
const interpolate=(vals,v)=>{
  if(v<=volts[0])return vals[0]
  for(let i=1;i<volts.length;i++)if(v<=volts[i])return vals[i-1]+(vals[i]-vals[i-1])*(v-volts[i-1])/(volts[i]-volts[i-1])
  return vals.at(-1)
}
const measured=[12,14.5],usual=13.9
// The desired correction is continuous even across the sparse 14.03–16.00 V segment.
// At every point in the measured range the rounded/interpolated correction must
// be within one half of a 0.01 ms table cell, not merely match the nodes.
for(const slope of [.033,-.033,.0465]){
  const next=run(axis,base,{volts:measured,usual,slope})
  let max=0
  for(let i=0;i<=250;i++){
    const v=12+i/100,delta=(interpolate(next,v)-interpolate(base,v))*.01
    max=Math.max(max,Math.abs(delta-slope*(usual-v)))
  }
  assert(max<=.005+1e-10,`interpolated error ${max} ms > half a cell for slope ${slope}`)
  console.log(`PASS actual 404 axis: slope ${slope}, maximum interpolation error ${max.toFixed(6)} ms`)
}
assert.deepEqual(run(axis,base,{volts:measured,usual,slope:0}),base)
// Corrections stay level beyond the active bracketing nodes; old margins and
// byte bounds remain unchanged for nodes that are not used by the measurement.
const ext=[80,...axis,250],b=[200,...base,18],n=run(ext,b,{volts:measured,usual,slope:.033})
assert.equal(n[0]-b[0],n[1]-b[1]);assert.equal(n[1]-b[1],n[2]-b[2]);assert.equal(n.at(-1)-b.at(-1),n.at(-2)-b.at(-2))
assert(run(axis,[255,255,255,0,0],{volts:measured,usual,slope:1}).every(x=>x>=0&&x<=255))
console.log('PASS zero correction, level extrapolation, and byte bounds')
const six=[210,108,72,56,36]
assert.deepEqual(run(axis,six,{volts:measured,usual,slope:.033},'413'),[217,115,78,56,33])
console.log('PASS 413 previous extrapolation retained')
