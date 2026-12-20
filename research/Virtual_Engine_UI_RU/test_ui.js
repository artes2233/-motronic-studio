'use strict';
const A=require('assert').strict,F=require('fs'),P=require('path'),B=require('./engine');
const from=(x)=>({interval:80000,duration:x.duration_model_cycles,
 initial:{RPM:x.rpm_nominal,P23:Number(x.phase_enabled),PIN0:0,PIN1:0,...Object.fromEntries(x.adc_raw10.map((n,i)=>['ADC'+i,n]))},
 rows:x.steps.map(y=>({s:'ADC'+y.adc_channel,t:y.cycle,v:y.raw10,m:'step'}))});
const checks={base:[409,8000],adc:[1665,8000],rpm:[409,12800]};
for(const [k,want] of Object.entries(checks)){
 const d='samples/'+k+'/',x=JSON.parse(F.readFileSync(d+'config.json')),r=JSON.parse(F.readFileSync(d+'run.json')),c=from(x);
 A.deepEqual(B.baseContract(c),x);
 A.equal(B.csv(c),F.readFileSync(d+'scenario.csv','utf8'));
 const t=B.trace(F.readFileSync(d+'trace.csv','utf8'));
 A.equal(r.status,'complete');
 A.match(r.summary,/resets=0 watchdog=0.*ROM_check=PASS/);
 A.deepEqual(['457C','4472'].map(n=>t.values[n].at(-1)[1]),want);
 A.equal(t.count,2250);
 console.log(k,'byte-exact CSV, exact JSON shape, real trace rows',t.count,'final',[...want]);
}
const base=from(JSON.parse(F.readFileSync('samples/base/config.json')));
const a={...base,rows:[{s:'RPM',t:12000000,v:2600,m:'ramp'},{s:'ADC0',t:18000000,v:777,m:'ramp'},{s:'PIN0',t:19000000,v:0xa0,m:'step'}]};
const csv=B.csv(a);
A.match(csv,/19000000;PIN;0;160/);A.match(csv,/18000000;ADC;0;777/);
A.throws(()=>B.baseContract(a),/CSV/);
A.throws(()=>B.csv({...base,initial:{...base.initial,ADC0:1024}}),/ADC0/);
A.throws(()=>B.csv({...base,rows:[{s:'ADC0',t:2,v:1,m:'step'},{s:'ADC0',t:2,v:2,m:'step'}]}),/Два изменения/);
A.throws(()=>B.trace('step;cycles;pc_hex;CD\n0;5;2080;0\n1;4;2080;0\n'),/порядок/);
const html=F.readFileSync('Motronic_405_Виртуальный_двигатель.html','utf8');
for(const [,src] of html.matchAll(/<script>([\s\S]*?)<\/script>/g))new (require('vm').Script)(src);
if(process.argv.includes('--browser'))(async()=>{
  const {chromium}=require('playwright');
  const b=await chromium.launch({executablePath:process.env.CHROMIUM||'/usr/bin/chromium',headless:true,args:['--no-sandbox']});
  try {
   const page=await b.newPage({acceptDownloads:true});let errors=[];
   page.on('pageerror',e=>errors.push(e.message));
   const url=require('url').pathToFileURL(P.resolve('Motronic_405_Виртуальный_двигатель.html')).href;
   await page.goto(url);
   await page.click('#sample');
   const dl=page.waitForEvent('download');await page.click('#csv');
   A.equal(F.readFileSync(await (await dl).path(),'utf8'),F.readFileSync('samples/adc/scenario.csv','utf8'));
   await page.locator('#output').setInputFiles('samples/adc/trace.csv');
   await page.waitForSelector('#graphs svg');
   A.ok(await page.locator('#graphs svg').count()>=5);
   A.match(await page.locator('#status').textContent(),/2250/);
   A.match(await page.locator('#graphs').textContent(),/1665/);
   await page.locator('#ADC0').fill('1024');await page.click('#csv');
   A.match(await page.locator('#msg').textContent(),/0 до 1023/);
   await page.locator('#loadjson').setInputFiles('samples/rpm/config.json');
   await page.waitForFunction(()=>document.getElementById('RPM').value==='3200');
   A.deepEqual(errors,[]);
   console.log('browser smoke: output CSV exact, native trace graphed, invalid ADC rejected, JSON fixture imported');
  }finally{await b.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
