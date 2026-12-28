// The looks of the window: every one is chosen from the menu, its letters can be read on every ground and on every table colour, nothing sticks out, the choice survives a restart.
const {chromium}=require(process.env.PLAYWRIGHT||'playwright'),assert=require('assert/strict'),ok=t=>console.log('PASS',t),shots=process.env.SHOTS
;(async()=>{
 const srv=require('./server.cjs')(),url=await new Promise(r=>srv.stdout.once('data',d=>r(String(d).trim()))),b=await chromium.launch(process.env.BROWSER_CHANNEL?{channel:process.env.BROWSER_CHANNEL}:{}),p=await b.newPage({viewport:{width:1440,height:860}}),errors=[];p.on('pageerror',e=>errors.push(e.message))
 // what sticks out, named in a failed check
 const why=()=>p.evaluate(()=>JSON.stringify({w:innerWidth,doc:document.documentElement.scrollWidth,head:document.querySelector('header').scrollWidth,foot:document.querySelector('footer').scrollWidth,out:[...document.querySelectorAll('header *,footer *,body>*')].filter(e=>e.getBoundingClientRect().right>innerWidth+1&&e.getClientRects().length).slice(0,6).map(e=>(e.id||e.className||e.tagName)+':'+Math.round(e.getBoundingClientRect().right))}))
 const wait=t=>p.waitForTimeout(t),wide=()=>p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth&&document.querySelector('header').scrollWidth<=innerWidth&&document.querySelector('footer').scrollWidth<=innerWidth)
 try{
  await p.goto(url);await p.waitForSelector('#grid td');await p.evaluate(()=>go('tune'));const ids=await p.evaluate(()=>Object.keys(LOOKS));assert.equal(ids.length,9)
  await p.click('#theme');assert.equal(await p.locator('#looks .look').count(),9);assert.equal(await p.locator('#looks [aria-pressed=true]').getAttribute('data-theme'),'dark')
  const poor=[]
  for(const id of ids){
   await p.click(`#looks [data-theme=${id}]`);assert.equal(await p.evaluate(()=>document.documentElement.dataset.theme),id);assert(await p.locator('#lookMenu').isVisible(),'the menu stays open to try the next one')
   poor.push(...await p.evaluate(id=>{ // contrast as in WCAG: 4.5 for text, 3 for bold letters on the accent
    const css=getComputedStyle(document.documentElement),cv=document.createElement('canvas').getContext('2d',{willReadFrequently:true}),rgb=c=>{cv.fillStyle='#000';cv.fillStyle=c;cv.fillRect(0,0,1,1);return[...cv.getImageData(0,0,1,1).data].slice(0,3)},C=n=>rgb(css.getPropertyValue(n).trim())
    const lum=c=>{const[r,g,b]=c.map(x=>(x/=255)<=.03928?x/12.92:((x+.055)/1.055)**2.4);return .2126*r+.7152*g+.0722*b},ratio=(a,b)=>{const[x,y]=[lum(a),lum(b)].sort((x,y)=>y-x);return(x+.05)/(y+.05)},bad=[],need=(what,a,b,min)=>{const r=ratio(a,b);if(r<min)bad.push(`${id}: ${what} ${r.toFixed(2)}`)}
    for(const g of['--bg','--panel'])for(const t of['--ink','--soft','--ok','--warn','--bad'])need(t+' on '+g,C(t),C(g),t==='--ink'?7:4.4);need('--ink on a button',C('--ink'),C('--btn'),7);need('on the accent',C('--accInk'),C('--acc'),3.5)
    for(const k of['look',...Object.keys(HEAT)])for(let t=0;t<=1;t+=.05)need(`table ${k} at ${t.toFixed(2)}`,rgb(getComputedStyle(document.querySelector('#grid td')).color),blend(stops(id,k),t),4.4)
    if(css.getPropertyValue('--h1').trim())for(let i=0;i<13;i++)need('--h'+i,C('--h'+i),C('--panel'),4.5);return bad},id))
   for(const pg of['tune','home','log','auto','diag','engine','file']){await p.evaluate(pg=>go(pg),pg);await wait(60);assert(await wide(),`${id}: ${pg} sticks out `+await why())}
   await p.setViewportSize({width:1100,height:680});await p.evaluate(()=>go('tune'));await wait(80);assert(await wide(),id+': narrow window');await p.setViewportSize({width:1440,height:860});await p.evaluate(()=>go('tune'));if(shots)await p.screenshot({path:`${shots}/look_${id}.png`})
   if(!await p.locator('#lookMenu').isVisible())await p.click('#theme')}
  assert.deepEqual(poor,[]);ok('nine looks: text and every table colour can be read, no page sticks out')
  // table colours and low rows are chosen apart from the look
  const cell=()=>p.evaluate(()=>[document.querySelector('#grid td').style.background,document.querySelector('#grid td').offsetHeight]);await p.click('#looks [data-theme=dark]');const was=await cell();await p.selectOption('#paint','rainbow');const now=await cell();assert.notEqual(now[0],was[0]);await p.selectOption('#paint','none');assert.match((await cell())[0],/var\(--cell\)/)
  await p.check('#denseBox');const low=await cell();assert(low[1]<=22&&was[1]>22,JSON.stringify([was,low]));await p.click('#looks [data-theme=blue]');assert.equal(await p.locator('#denseBox').isChecked(),true);ok(`colours of the tables and low rows apart from the look: ${was[1]} → ${low[1]} px`)
  assert.deepEqual(await p.evaluate(async()=>{await document.fonts.ready;return['500 14px Jura','700 14px Jura','500 14px Sofia','700 14px Sofia','500 14px Golos','700 14px Golos'].map(async f=>(await document.fonts.load(f,'Карта 12')).length).reduce(async(a,b)=>[...await a,await b],[])}),[2,2,2,2,2,2]);ok('the letters come from the program itself')
  await p.reload();await p.waitForSelector('#grid td');assert.deepEqual(await p.evaluate(()=>[document.documentElement.dataset.theme,paint,document.documentElement.classList.contains('dense')]),['blue','none',true]);ok('the choice survives a restart')
  // readings on a scale: the needle, the bar and the mark stand where the number is
  await p.evaluate(()=>go('home'));await p.click('[data-src=bench]');await p.click('#start');await p.waitForFunction(()=>state.source==='virtual'&&state.frame?.rpm>600&&!state.frame.cranking,null,{timeout:60000});await wait(500);const v=await p.evaluate(()=>[+document.querySelector('.g').style.getPropertyValue('--v'),state.frame.rpm/7000]);assert(Math.abs(v[0]-v[1])<.03,v.join());ok('the marks follow the readings')
  assert.deepEqual(errors,[])
 }finally{await b.close();srv.kill()}
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
