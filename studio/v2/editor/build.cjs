const fs=require('fs'),ts=require('typescript'),crypto=require('crypto')
const read=p=>fs.readFileSync(p,'utf8'), file=p=>JSON.parse(read(p))
const comp=p=>ts.transpileModule(read(p),{compilerOptions:{target:ts.ScriptTarget.ES2021,module:ts.ModuleKind.CommonJS,esModuleInterop:true,jsx:ts.JsxEmit.React}}).outputText
const load=(p,modules)=>{const e={};new Function("exports","require",comp(p))(e,id=>{if(!(id in modules))throw Error(id);return modules[id]});return e}
const math=load("shared/math.ts",{}),deps={'../shared/math.js':math,'node:crypto':crypto}
const {parseBinary}=load('server/motronic.ts',deps)
const rom=fs.readFileSync('../runtime-win/7951.bin'), parsed=parseBinary(rom,'7951.bin')
const sha=parsed.ecu.sha256
if(sha!=='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822')throw Error('B25')
let maps=parsed.maps.filter(m=>m.source==='ECU_PTR')
const hex=x=>x.toString(16).toUpperCase()
const old=file('../data/historic_b25_labels.json').entries
const names={F0FC:'Множитель в расчёте топлива',F043:'Поправка в расчёте впрыска',F425:'Слагаемое цели зажигания',F20A:'Нагрузка по коду дросселя',F337:'Температурная поправка УОЗ',F7FC:'Порог контура ХХ',EF24:'Порог ветвления D4 / CD',F8C4:'Накопитель по C9',F838:'Вклад в 46D0',F3AB:'Зажигание • полная нагрузка'}
const body=read('../data/tracker/body-index.csv').trim().split(/\r?\n/).slice(1)
if(maps.length!==99)throw Error('catalog')
maps=maps.map((m,i)=>{
 const [id,addr,slot,start,end,r,c]=body[i].split(',')
 const axes=body[i].split('"')[1].split(';').map(k=>k.trim())
 if(hex(m.headerAddr)!==addr||m.dataAddr+32768!==parseInt(start,16)||m.rows!=r||m.cols!=c||hex(m.ptrSlot)!==slot||m.dataAddr+m.rows*m.cols+32768!==parseInt(end,16)||axes.some((a,k)=>{let ax=k?m.xAxis:m.yAxis;return a!==hex(ax.varId).padStart(2,'0')+':'+ax.raw.join(',')}))throw Error(addr)
 let label=old.find(h=>h.header_cpu===addr)?.description||m.title
 return {...m,index:i+1,title:names[addr]||label,tag:addr,legacy:!names[addr]||addr==='F3AB',description:'B25 • '+addr+' • RAW',kb44Note:'',eq:'X',unit:'RAW',decimals:0,xAxis:{...m.xAxis,phys:m.xAxis.raw,eq:'X',unit:'RAW'},yAxis:{...m.yAxis,phys:m.yAxis.raw,eq:'X',unit:'RAW'}}
})
const scalars=file('../data/stock-scalars.json').entries.map(k=>[k.cpu_address_hex,k.role_verified_b25?k.label:'Поле RAW',k.width_bytes,k.variants.b25.raw_bits_unsigned])
const catalogSource=read('../data/dme31-jobs.json')
if(crypto.createHash('sha256').update(catalogSource).digest('hex')!=='a326080b6c4f18343c61bc49fc4bb2d95b81232e46c6948176dfa3446dbf9b3a')throw Error('DME31 catalog source mismatch')
const payload={zeroCalArchive:file('../data/zero-cal-readonly-archive-summary.json'),dme31Catalog:JSON.parse(catalogSource),engine:read("vendor/m50.b64").trim(),maps,scalars,sha,bin:rom.toString('base64'),archive:read('../data/dme31.csv'),coverage:read('../data/coverage.csv')}
let modules={'../tools/datalogger/logger':read('../tools/datalogger/logger.js')}
for(let [name,src] of Object.entries({'react':'react','react-dom':'react-dom','react-dom/client':'react-dom-client','scheduler':'scheduler'}))modules[name]=read('vendor/'+src+'.production.js')
for(const p of ['../offline/autotune/msl-evidence.mjs','../offline/autotune/msl-demo.mjs','src/MslMixtureReview.tsx','../offline/autotune/offline-autotune.mjs','../offline/autotune/demo-input.mjs','src/mixtureReview.ts','../offline/autotune/live-autotune.mjs','src/LiveWideband.tsx','src/MixtureCorrections.tsx','src/calibrationCompare.ts','src/calibrationXdf.ts','../offline/autotune/recommendation-profile.mjs','../offline/autotune/recommendation-review.mjs','src/CalibrationRecommendation.tsx','src/CalibrationReview.tsx','server/xdf.ts','shared/math.ts','src/components/Surface3D.tsx','src/components/Curve2D.tsx','src/mac.ts','src/project.ts','src/plant.ts','src/fuelStudy.ts','src/FuelLab.tsx','src/mapUnits.ts','src/b25Prestart.ts','src/stockVmIo.ts','src/stockVmObservations.ts','src/mafLut.ts','src/MafPanel.tsx','src/MapTraceLine.tsx','src/mapTrail.ts','src/currentMapEvidence.ts','src/deskPedal.ts','src/DeskControls.tsx','src/engineSound.ts','src/runtime.ts','src/dme31Data.ts','src/diagnosticStatusAdapter.ts','src/dme31CatalogStatus.ts','src/dme31Fault.ts','src/dme31FaultHistory.ts','src/dme31Jobs.ts','src/disLocalDiagnostics.ts','src/Dme31Guided.tsx','src/DisWorkspace.tsx','src/Dme31Session.tsx','src/Dme31.tsx','src/dynoPlant.ts','src/dynoRun.ts','src/DynoPanel.tsx','src/VmTorqueView.tsx','src/torqueBalance.ts','src/idleFeedback.ts','src/thermalCore.ts','src/thermalBalance.ts','src/startLifecycle.ts','src/StartLifecyclePanel.tsx','src/engineFaultWindow.ts','src/EngineFaultCard.tsx','src/Engine.tsx','src/Timeline.tsx','src/mapFinder.ts','src/lab.ts','src/Panels.tsx','src/zeroCalArchive.ts','src/ArchiveLogger.tsx','src/Kw71Connect.tsx','src/ecuExplorerEvidence.ts','src/ecuPassportModel.ts','src/calibrationGapModel.ts','src/coverageGapEvidence.ts','src/CoverageGapPanel.tsx','src/EcuExplorer.tsx','src/mapImpactModel.ts','src/MapImpactLab.tsx','src/StudioShell.tsx','src/studioLayout.ts','src/WorkspaceLayout.tsx','src/KlineConnect.tsx','src/editGuards.ts','src/autotuneStore.ts','src/liveTelemetry.ts','src/Gauges.tsx','src/NewSession.tsx','src/RedesignPanels.tsx','src/App.tsx','src/mapPresentation.ts','src/StudioV2.tsx'])modules[p.replace(/\.(?:tsx?|mjs)$/,'')]=comp(p)
const table=Object.entries(modules).map(([name,src])=>JSON.stringify(name)+':function(require,exports,module){\n'+src+'\n}').join(',\n')
const script=`window.MO=${JSON.stringify(payload)};window.STUDIO_KEY="__MOTRONIC_LOCAL__";(function(){let modules={${table}},cache={};
function load(id){if(typeof modules[id]!=='function')throw Error('Studio module not bundled: '+id);if(cache[id])return cache[id].exports;let m=cache[id]={exports:{}};
modules[id](s=>{if(s.startsWith('.')){let parts=id.split('/');parts.pop();for(let k of s.split('/')){if(k==='..'){if(parts.length&&parts.at(-1)!=='..')parts.pop();else parts.push('..')}else if(k!=='.')parts.push(k)}s=parts.join('/').replace(/\\.m?js$/,'')}return load(s)},m.exports,m);return m.exports}load('src/StudioV2')})();`
// Roboto / Roboto Condensed (Apache-2.0, vendor/fonts/LICENSE), subset to Latin + Cyrillic; embedded so the offline window needs no network.
function fontFaces(){return [['Roboto',400],['Roboto',500],['Roboto Condensed',400],['Roboto Condensed',500]].map(([f,w])=>"@font-face{font-family:'"+f+"';font-weight:"+w+";font-display:block;src:url(data:font/ttf;base64,"+fs.readFileSync('vendor/fonts/'+f.replace(' ','')+'-'+w+'.ttf').toString('base64')+") format('truetype')}").join('')}
const legacyCss=['studio','engine','dme31','classic','mapsWorkspace','fuelLab','disWorkspace','studioShell','mixtureCorrections','archiveLogger','kw71Connect','calibrationReview','ecuExplorer','dyno','mapImpactLab','studioWorkspace','redesign'].map(n=>read('src/'+n+'.css')).join('')+fontFaces()
payload.expertCss=legacyCss
// Recompute the payload after adding isolated expert styles. No old CSS enters the main document.
const mainScript=script.replace(/window.MO=.*?;window.STUDIO_KEY=/s,'window.MO='+JSON.stringify(payload)+';window.STUDIO_KEY=')
fs.writeFileSync('../Studio.html','<!doctype html><html lang="ru"><meta charset="utf-8"><title>Motronic Studio · Alpha 6</title><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="icon" href="data:,"><style>'+fontFaces()+read('src/studioV2.css')+'</style><!-- '+['MacTuner','react','react-dom','scheduler'].map(n=>read('vendor/'+n+'-LICENSE')).join('\n')+' --><div id="root"></div><script>'+mainScript.replace(/<\/script/gi,'<\\/script')+'</script></html>')
console.log('Studio V2: new shell + tuning screen; old styles isolated to expert documents')
