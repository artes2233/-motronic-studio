const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path'),vm=require('node:vm')
const ts=require('../editor/node_modules/typescript')
const dir=path.resolve(__dirname,'..')
const html=fs.readFileSync(path.join(dir,'Studio.html'),'utf8')
const code=html.slice(html.indexOf('<script>')+8,html.lastIndexOf('</script>'))
const box={window:{},atob,Uint8Array,Blob}
vm.runInNewContext(code.replace("load('src/App')})();","window.test=load})();"),box)
const load=box.window.test
let state=[],i=0,root
const react={createElement:(type,props,...children)=>({type,props,children}),Fragment:Symbol(),useMemo:f=>f(),useEffect(){},
 useRef(v){const k=i++;return state[k]??(state[k]={current:v})},
 useState(v){const k=i++,local=state;if(!(k in local))local[k]=typeof v==='function'?v():v;return [local[k],x=>{local[k]=typeof x==="function"?x(local[k]):x}]}}
global.window={};global.document={getElementById:()=>({})}
const frame={slot:32,tick:10560000,rpm:900,ect:82,pedal:0,load:11,air:20,ram:[21,0,0,80,0,0,0,0],model:{mafV:2.407,tpsV:.50,battery:13.8,o2:.52,holdRpm:0}}
const live={view:{frame,hits:[],history:[],run:'1'.repeat(32),done:false},running:true,busy:false,samples:[],call(){}}
const mock=()=>null
const imports={react,'react-dom/client':{createRoot:()=>({render:x=>{root=x}})},'./runtime':{linked:true,useMonitor:()=>live,ram:['CD','D2','D4','AE','44D8','44D9','44E2','44E3']},
 './Engine':mock,'./DeskControls':mock,'./Timeline':mock,'./Panels':{blank:'',Finder:mock,Hex:mock,Versions:mock,Dyno:mock,Xdf:mock},
 './components/Curve2D':{Curve2D:mock},'./components/Surface3D':{Surface3D:mock}}
function compile(name){
 const output=ts.transpileModule(fs.readFileSync(path.join(dir,'editor','src',name+'.tsx'),'utf8'),{compilerOptions:{target:ts.ScriptTarget.ES2021,module:ts.ModuleKind.CommonJS,esModuleInterop:true,jsx:ts.JsxEmit.React}}).outputText
 const e={};new Function('require','exports',output)(key=>imports[key]??load('src/'+key.slice(2)),e);return e
}
const panel=compile('MafPanel').default
imports['./MafPanel']=panel;compile('App')
const all=(node,match)=>Array.isArray(node)?node.flatMap(n=>all(n,match)):!node||typeof node!=='object'?[]:[...(match(node)?[node]:[]),...all(node.children??[],match)]
const app=()=>{i=0;return root.type(root.props??{})}
let tree=app()
const button=all(tree,x=>x.props?.className==='mafTreeButton')[0];assert.ok(button);assert.equal(button.props['aria-pressed'],false)
button.props.onClick();tree=app()
const targetButton=all(tree,x=>x.type==='button'&&x.children.some(c=>c&&c.type==='code'&&c.children.includes('F425')))[0]
assert.ok(targetButton);targetButton.props.onClick();tree=app()
assert.equal(all(tree,x=>x.type===panel).length,0,'clicking a normal map closes MAF')
assert.ok(all(tree,x=>x.props?.className==='tabs')[0].children.flat().some(x=>x?.props?.className==='sel'&&x.children[0].children[0]==='F425'))
all(tree,x=>x.props?.className==='mafTreeButton')[0].props.onClick();tree=app()
const mounted=all(tree,x=>x.type===panel)[0];assert.ok(mounted,'click should mount actual MAF panel')
assert.equal(mounted.props.frame,frame)
assert.equal(all(tree,x=>x.type===mock&&x.props?.running===true).length,1,'desk pedal remains available')
const appState=state;state=[];i=0
let p=panel(mounted.props), get=(key,val)=>all(p,x=>x.props?.[key]===val)
assert.equal(get('data-testid','maf-preview')[0].props['data-index'],40)
assert.equal(get('className','mafRowHot')[0].props['data-maf-row'],40)
frame.model.mafV=2.915;i=0;p=panel(mounted.props)
assert.equal(get('data-testid','maf-preview')[0].props['data-index'],80)
i=0;p=panel({...mounted.props,frame:null})
const manual=get('aria-label','Проверочный код ADC0')[0];assert.ok(manual)
manual.props.onChange({target:{value:'1023'}});i=0;p=panel({...mounted.props,frame:null})
assert.equal(get('data-testid','maf-preview')[0].props['data-index'],255)
assert.equal(get('data-maf-row',255).length,1)
p.children[0].children[0].props.onClick()
state=appState;assert.equal(all(app(),x=>x.type===panel).length,0,'back should return to maps')
console.log('PASS compiled Studio App: MAF button mounts table next to pedal, live-input cursor changes, offline ADC and return to maps')
