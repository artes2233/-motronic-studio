// The owner's Full Online of the V8 (404, 404 with EWS, 484) and of 413 and 506 on the bench, without a window (Core/FrameBench.cs). It keeps no map in RAM by itself: the first
// edit copies the table into the window and turns its address there. Checked here: the engine runs on it, an edit of the fuel acts within a second and undo takes it back, all
// the main maps fit together, a full window and a place outside of it are refused with the reason, the file stays as it was, the link comes back after the engine is started again.
// Bench only: FrameBench is made by the virtual ECU alone. Usage: node zc404.cjs [block,...] [baud,...]
const fs=require('fs'),path=require('path'),assert=require('assert/strict'),wait=t=>new Promise(r=>setTimeout(r,t)),root=path.join(__dirname,'../../..')
async function one(id,bauds){
  const srv=require('./server.cjs')({MOTRONIC_FAST:'1'}),url=await new Promise(o=>srv.stdout.once('data',d=>o(String(d).trim()))),key=(await(await fetch(url)).text()).match(/studio-key" content="([^"]+)/)[1]
  const api=async(p,b,bin)=>{const r=await fetch(url+'/api/'+p,{method:b===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':bin?'application/octet-stream':'application/json'},body:b===undefined?undefined:bin?b:JSON.stringify(b)}),j=await r.json();if(!r.ok)throw Error(j.error);return j}
  const time=async()=>(await api('state')).frame?.t??0,secs=async n=>{const t=await time();while(await time()<t+n)await wait(20)},knob=(what,value)=>api('control',{what,value})
  const save=async()=>Buffer.from(await(await fetch(url+'/api/save',{headers:{'X-Key':key}})).arrayBuffer())
  const look=async()=>{await secs(2);let n=0,o={per:0,afr:0},t=await time(),last=-1;for(;;){const f=(await api('state')).frame;if(f.t!==last){last=f.t;o.afr+=f.afr;o.per+=f.fuelWord/(f.airGs/f.rpm);n++;assert.equal(f.resets,0)}if(f.t>t+3)break;await wait(5)}for(const k in o)o[k]/=n;return o}
  try{
    await api('open?name=x.bin',fs.readFileSync(path.join(root,`firmware/blocks/${id}.bin`)),true);const file=await save(),c=await api('cal'),cal=Buffer.from(c.data,'hex'),cat=await api('catalog'),said=[]
    const bytes=(m,f)=>{const n=m.rows*m.cols*m.bits/8,o=m.addr-c.start,old=cal.subarray(o,o+n),next=Buffer.from(old);f(next);return{addr:m.addr,expected:old.toString('hex'),next:next.toString('hex')}},turn=m=>bytes(m,b=>{b[b.length-1]^=1})
    const fuel=cat.maps.filter(m=>m.title.startsWith('Топливо: обычная езда')&&m.main)
    assert((await api('state')).file.block.benchBauds.includes(31250));await api('bench',{what:'lambda',value:0})
    for(const baud of bauds){
      await api(`ecu/start?coolant=85&baud=${baud}`,{});for(const end=Date.now()+60000;;){await wait(60);const s=await api('state');if(s.error)throw Error(s.error);if(s.frame?.rpm>600&&!s.frame.start&&s.link?.rate>0)break;assert(Date.now()<end,'the engine does not start or the link is gone')}
      assert.match((await api('state')).link.mark,/^ZCAL4/);await secs(4);await knob('pedal',14);await secs(1);await knob('load',45);await secs(8);const a=await look()
      const t0=Date.now();await api('patch',fuel.map(m=>bytes(m,b=>{for(let i=0;i<b.length;i++)b[i]=Math.min(255,Math.round(b[i]*1.1))})));const ms=Date.now()-t0,b=await look();await api('undo',{});const d=await look(),r=b.per/((a.per+d.per)/2)
      assert(r>1.07&&r<1.13&&Math.abs(d.per/a.per-1)<.03,`${id} ${baud}: injection for the air ×${r}, back ×${d.per/a.per}`)
      const s0=(await api('state')).link;await knob('load',0);await knob('pedal',0);said.push(`${baud}: fuel ×1.1 in ${ms} ms, injection ×${r.toFixed(3)}, ${s0.rate} answers a second`)
      if(baud===bauds.at(-1)){
        // every main map that is a table goes in and out, one after another; the air meter curve and the constants do not fit all together, the constants of the mass check cannot move at all
        const main=cat.maps.filter(m=>m.main&&m.id!==1000).concat(cat.maps.find(m=>m.id===1000)),held=[];let full=0;for(const m of main)try{await api('patch',[turn(m)]);held.push(m.title);await api('undo',{})}catch(e){assert.match(e.message,/заполнена/);full++}
        assert(full>0&&held.length>=main.length-3,`${held.length} of ${main.length}`)
        await assert.rejects(api('patch',[turn(cat.maps.find(m=>m.title==='ДМРВ: ошибка, если расход больше'))]),/в ОЗУ её нет/);said.push(`${held.length} of ${main.length} main maps at once`)
        // the engine is stopped and started: the clock of the program begins again, it hangs up, the bench dials again and the window still has its tables
        await knob('kill',1);await secs(4);await knob('kill',0);await api('bench/start',{}).catch(()=>0);await secs(6);const l=(await api('state')).link;assert(l&&l.age<2,'the link after a new start '+JSON.stringify(l));await api('patch',[turn(main.find(m=>held.includes(m.title)))]);await api('undo',{})}
      await api('ecu/stop',{});while((await api('state')).source!=='none')await wait(50)}
    assert((await save()).equals(file),'the file is as it was');console.log(`PASS ${id}: ${said.join('; ')}`)
  }finally{srv.kill()}}
;(async()=>{const ids=(process.argv[2]||'404,404ews,484,413,413m3').split(','),bauds=(process.argv[3]||'10400,31250').split(',').map(Number);let bad=0;for(const id of ids)await one(id,bauds).catch(e=>{bad++;console.error('FAIL',id,e.message.slice(0,900),e.stack.split('\n').find(l=>/zc404/.test(l)))});process.exit(bad?1:0)})()
