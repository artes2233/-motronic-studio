const assert=require('node:assert/strict'),fs=require('node:fs'),ts=require('../editor/node_modules/typescript')
const code=ts.transpileModule(fs.readFileSync('studio/v2/editor/src/Engine.tsx','utf8'),{compilerOptions:{target:ts.ScriptTarget.ES2021,module:ts.ModuleKind.CommonJS,esModuleInterop:true,jsx:ts.JsxEmit.React}}).outputText
let ix=0,effects=[],dirty=false
const hooks=[]
const react={createElement:(type,props,...children)=>({type,props,children}),useState(value){const i=ix++;if(!(i in hooks))hooks[i]=value;return [hooks[i],v=>{hooks[i]=v;dirty=true}]},
 useRef(value){const i=ix++;return hooks[i]??(hooks[i]={current:value})},useEffect(fn,deps){let i=ix++,old=hooks[i];if(!old||deps.some((d,j)=>d!==old.deps[j]))effects.push(()=>{old?.clean?.();hooks[i]={deps,clean:fn()}})}}
const calls=[]
let delay,done
const Audio=class {constructor(){calls.push('new audio')}
 resume(){return Promise.resolve()}
 async decode(raw){calls.push(['decode',raw.byteLength]);if(delay)await new Promise(r=>done=r);return {duration:1}}
 useRecording(d,start,length,rpm){calls.push(['record',start,length,rpm])}
 update(f,active){calls.push(['audible',!!f&&active])}
 resetRecording(){calls.push('synth')}
 close(){calls.push('closed')}
}
global.AudioContext=class{}; global.window={clearTimeout,MO:{sample:'AAAA'.repeat(40),engine:''}};global.atob??=(s=>Buffer.from(s,'base64').toString('binary'))
const mod={};new Function('require','exports',code)(k=>({'react':react,'react-dom':{createPortal:()=>{}},'./project':{maps:[]},'./runtime':{linked:true},'./plant':{warmPlant:()=>()=>{},keys:[],flags:[]},'./engineSound':{EngineSound:Audio}}[k]),mod)
const vm={running:true,view:{frame:{rpm:950,pedal:0,load:11,air:20,ect:82,tick:320000,model:{running:true,holdRpm:0,brakeNm:1,torque:50}},run:'test',hits:[]},samples:[]}
let visible=true,out
const redraw=()=>{do{ix=0;dirty=false;effects=[];out=mod.default({visible,vm,staged:[0,11,20,0]});effects.forEach(e=>e())}while(dirty);return out}
function find(x,s){if(Array.isArray(x))return x.map(t=>find(t,s)).find(Boolean);if(!x||typeof x!=='object')return;if(x.children.includes(s))return x;return find(x.children,s)}
const tick=()=>new Promise(r=>setImmediate(r))
;(async()=>{
 redraw();assert.equal(calls.length,0,'initial render must not create or play audio')
 await find(out,'Звук: выкл.').props.onClick();redraw()
 assert.deepEqual(calls.filter(Array.isArray),[['decode',120],['record',0,.8,1180],['audible',true]])
 const before=calls.length;visible=false;assert.equal(redraw(),null);assert.equal(calls.length,before,'hidden cockpit should keep audio graph intact')
 const valid=vm.view.frame;vm.view.frame=null;redraw();assert.deepEqual(calls.at(-1),['audible',false],'missing frame mutes even on Maps')
 vm.view.frame=valid;redraw();assert.deepEqual(calls.at(-1),['audible',true])
 visible=true;redraw();assert.ok(find(out,'Звук: вкл.'));assert.equal(calls.filter(x=>x==='new audio').length,1)
 find(out,'Выбрать синтез').props.onClick();redraw()
 await find(out,'Звук: вкл.').props.onClick();redraw()
 await find(out,'Звук: выкл.').props.onClick();redraw();assert.equal(calls.filter(x=>Array.isArray(x)&&x[0]==='decode').length,1)
 delay=true;const prep=find(out,'Пример: запись BMW').props.onClick();await tick();redraw()
 await find(out,'Загрузка звука…').props.onClick();done();await prep;redraw()
 assert.ok(find(out,'Звук: выкл.'));assert.deepEqual(calls.at(-1),['audible',false]);assert.equal(calls.filter(x=>Array.isArray(x)&&x[0]==='record').length,1,'mute wins over delayed decode')
 hooks.forEach(x=>x?.clean?.());assert.equal(calls.at(-1),'closed')
 assert.match(fs.readFileSync('studio/v2/editor/src/App.tsx','utf8'),/<Engine visible=\{engine\}/)
 console.log('PASS audio lifecycle through compiled Engine: default sample, hidden continuation, stale silence, optional synth, cancel pending decode, release on unmount')
})().catch(e=>{console.error(e);process.exitCode=1})
