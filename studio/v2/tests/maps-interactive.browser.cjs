'use strict';
// Real Alpha 6 app entry with the offline bundle; no VM transport/worker or device.
const assert=require('node:assert/strict'),path=require('node:path'),{pathToFileURL}=require('node:url');
const {chromium}=require('playwright-core');
(async()=>{
 const browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{channel:'msedge'})});
 try{
  const p=await browser.newPage({viewport:{width:1440,height:900}}),errors=[],remote=[];
  p.on('pageerror',e=>errors.push(e.message));p.on('request',r=>{if(/^https?:/.test(r.url()))remote.push(r.url())});
  p.setDefaultTimeout(12000);
  await p.goto(pathToFileURL(process.env.STUDIO_HTML||path.resolve(__dirname,'../Studio.html')).href);
  const b=name=>p.getByRole('button',{name,exact:true});
  const grid=p.getByRole('grid',{name:/^Ячейки карты /});
  const cell=i=>grid.locator('[data-i="'+i+'"]');
  const choice=()=>grid.getByRole('gridcell',{selected:true});
  const raw=p.getByRole('textbox',{name:'Значение RAW'});
  const selected=async(tag,i,count)=>{
   assert.equal(await grid.getAttribute('aria-activedescendant'),'maps-cursor-'+tag+'-'+i);
   assert.equal(await grid.locator('[data-active=true]').count(),1);
   assert.equal(await cell(i).getAttribute('data-active'),'true');
   assert.equal(await choice().count(),count);
  };
  const edit=async(i,v)=>{await cell(i).dblclick();assert.equal(await raw.evaluate(e=>e===document.activeElement),true);await raw.fill(String(v));await raw.press('Enter');assert.equal(await cell(i).textContent(),String(v));};
  await b('← Карты').click();await b('Таблица').click();
  await cell(11).click();await grid.press('ArrowRight');await selected(27,11,1); // no row wrap
  await grid.press('ArrowDown');await selected(27,23,1);
  await grid.press('Shift+ArrowLeft');await grid.press('Shift+ArrowDown');await selected(27,34,4);
  await p.getByRole('searchbox').focus();await p.keyboard.press('ArrowDown');await selected(27,34,4); // not a global interception
  const rect=async i=>{const a=await cell(i).boundingBox();assert.ok(a);return [a.x+a.width/2,a.y+a.height/2];};
  await p.mouse.move(...await rect(26));await p.mouse.down();await p.mouse.move(...await rect(0),{steps:8});await p.mouse.up();await selected(27,0,9);
  await p.mouse.move(...await rect(14));await selected(27,0,9); // hovering after release cannot extend
  for(const view of ['2D','3D','Вместе','Таблица']){
   await b(view).click();
   if(view==='2D'||view==='3D')assert.equal(await grid.count(),0);
   else await selected(27,0,9);
   assert.equal(await p.locator('.maps-cell-index').textContent(),'R1 · C1');
  }
  const tab=tag=>p.getByRole('group',{name:'Открытые карты'}).getByRole('button',{name:tag,exact:true});
  await tab('F425').click();await selected(58,0,1);await cell(3).click();
  await tab('F0FC').click();await selected(27,0,9);
  await tab('F425').click();await selected(58,3,1);await tab('F0FC').click();
  await grid.press('Control+a');await selected(27,191,192);
  await cell(0).click();assert.equal(await b('Интерполяция').isEnabled(),false);
  await edit(0,120);await edit(1,210);await edit(2,140);
  await cell(0).click();await grid.press('Shift+End');await selected(27,11,12);
  await cell(0).click();await grid.press('Shift+ArrowRight');await grid.press('Shift+ArrowRight');await selected(27,2,3);
  assert.equal(await b('Интерполяция').isEnabled(),true);await b('Интерполяция').click();
  assert.equal(await cell(1).textContent(),'130');await selected(27,2,3);
  await grid.focus();await grid.press('Control+z');assert.equal(await cell(1).textContent(),'210');await selected(27,2,3);
  await b('Повторить правку').click();assert.equal(await cell(1).textContent(),'130');
  await b('Отменить правку').click();assert.equal(await cell(1).textContent(),'210');
  await cell(1).click();await grid.press('F2');assert.equal(await raw.evaluate(e=>e===document.activeElement),true);
  await raw.fill('999');await raw.press('Escape');assert.equal(await cell(1).textContent(),'210');assert.equal(await raw.inputValue(),'210');
  await b('Сгладить').click(); assert.equal(await cell(1).textContent(),'170');
  assert.equal(await p.locator('.maps-origin').textContent(),'Локальный черновик');
  assert.equal(await p.locator('.maps-units-chip').textContent(),'RAW');
  await p.getByRole('combobox',{name:'Шкала карты'}).selectOption('xdf-ratio');
  await b('Δ RAW').click(); assert.equal(await p.locator('.maps-units-chip').textContent(),'Δ RAW');
  assert.equal(await p.locator('.archiveLocator,.traceHead,[data-testid=map-operating-head]').count(),0);
  assert.deepEqual(errors,[]);assert.deepEqual(remote,[]);
  console.log('PASS Chromium offline grid: one cursor, edges, Shift range, reverse drag/release, multiple views/tabs, edit/cancel, interpolate/smooth, undo/redo, RAW/delta and draft provenance; no VM or hardware');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
