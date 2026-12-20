const assert=require('node:assert/strict'), fs=require('node:fs'), ts=require('../editor/node_modules/typescript')
const compile=name=>ts.transpileModule(fs.readFileSync('studio/v2/editor/src/'+name,'utf8'),{compilerOptions:{target:ts.ScriptTarget.ES2021,module:ts.ModuleKind.CommonJS,esModuleInterop:true,jsx:ts.JsxEmit.React}}).outputText
const pure={};new Function('exports',compile('deskPedal.ts'))(pure)
let state=[],i=0,jobs=[],renderNeeded=false
const react={createElement:(t,p,...children)=>({t,p,children}),useState(initial){const key=i++;if(!(key in state))state[key]=initial;return [state[key],v=>{if(state[key]!==v){state[key]=v;renderNeeded=true}}]},
 useRef(v){return state[i]??(state[i++]={current:v})},
 useEffect(f,deps){const key=i++,old=state[key];if(!old||deps.some((x,k)=>x!==old.deps[k]))jobs.push(()=>{old?.cleanup?.();state[key]={deps,cleanup:f()}})}
}
react.useRef=function(v){const key=i++;return state[key]??(state[key]={current:v})}
const subs=new Map(),tick=new Map();let clock=0,key=0
const listeners={addEventListener:(k,cb)=>subs.set(k,cb),removeEventListener:(k,cb)=>{if(subs.get(k)===cb)subs.delete(k)}}
global.window={...listeners,setInterval(cb){tick.set(++key,cb);return key},clearInterval(k){tick.delete(k)}}
global.document={...listeners,hidden:false}
global.HTMLElement=class{constructor(tagName,type=''){this.tagName=tagName;this.type=type;this.isContentEditable=false}getAttribute(){return null}}
Object.defineProperty(global,'performance',{value:{now:()=>clock}})
const moduleExports={};new Function('require','exports',compile('DeskControls.tsx'))(k=>k==='react'?react:pure,moduleExports)
let sent=[],out,props={run:'A',running:true,enabled:true,busy:false,staged:[10,11,20,4500],frame:null,crank(){},send(v){sent.push(v);props.staged=v;renderNeeded=true}}
function render(){do{i=0;jobs=[];renderNeeded=false;out=moduleExports.default(props);jobs.forEach(f=>f())}while(renderNeeded)}
function event(k,tag='BODY',type='',repeat=false){
 const e={target:new HTMLElement(tag,type),code:'Space',repeat,defaultPrevented:false,preventDefault(){this.defaultPrevented=true}}
 subs.get(k)?.(e);render();return e
}
function more(n){for(let j=0;j<n;j++){clock+=60;[...tick.values()].forEach(f=>f());render()}}
render()
assert.equal(event('keydown','INPUT','number').defaultPrevented,false);more(3);assert.equal(sent.length,0)
assert.ok(event('keydown','INPUT','range').defaultPrevented)
more(22);assert.ok(sent.some(v=>v[0]>10&&v[0]<80));assert.equal(props.staged[0],100)
assert.ok(event('keydown','BODY','',true).defaultPrevented);assert.equal(tick.size,1)
event('keyup');more(15);assert.deepEqual(props.staged,[10,11,20,4500]);assert.equal(tick.size,0)
event('keydown');more(5);assert.ok(props.staged[0]>10)
subs.get('blur')();render();assert.deepEqual(props.staged,[10,11,20,4500]);assert.equal(tick.size,0)
event('keydown');more(4);props={...props,run:'B',staged:[0,11,20,0]};render()
const n=sent.length;more(4);assert.equal(sent.length,n);assert.deepEqual(props.staged,[0,11,20,0])
console.log('PASS compiled map-side keyboard: partial ramp then full, repeat, release, text field, blur, run isolation and unchanged brake/settings')
