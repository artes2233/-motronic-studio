// Export the project's unmodified baseline image through the same HTTP route used by the file panel.
// File-only: no ECU, serial port, or worker is required.
const fs=require('fs'),path=require('path'),assert=require('assert/strict')
const root=path.join(__dirname,'../../..')
;(async()=>{
  const srv=require('./server.cjs')(),url=await new Promise((resolve,reject)=>{srv.stdout.once('data',d=>resolve(String(d).trim()));srv.once('exit',n=>reject(Error('Headless exited '+n)))})
  try{
    const html=await(await fetch(url)).text(),key=html.match(/studio-key" content="([^"]+)/)[1]
    assert(html.includes('id="originalGo"'),'original download is present in file panel')
    assert((await(await fetch(url+'/file.js')).text()).includes('/api/save/original?k='))
    const api=async(p,b,bin=false)=>{const r=await fetch(url+'/api/'+p,{method:b===undefined?'GET':'POST',headers:{'X-Key':key,'Content-Type':bin?'application/octet-stream':'application/json'},body:b===undefined?undefined:bin?b:JSON.stringify(b)});const j=await r.json();assert(r.ok,j.error);return j}
    const download=async(route)=>{const r=await fetch(url+'/api/'+route,{headers:{'X-Key':key}});assert.equal(r.status,200);return {data:Buffer.from(await r.arrayBuffer()),name:r.headers.get('content-disposition')}}
    const read=p=>fs.readFileSync(path.join(root,p))
    const paths=['firmware/7951/7951.bin',...fs.readdirSync(path.join(root,'firmware/blocks')).filter(n=>n.endsWith('.bin')).map(n=>'firmware/blocks/'+n)]
    for(const file of paths){
      const d=read(file),name=path.basename(file)
      await api('open?name='+encodeURIComponent(name),d,true)
      // Opening schedules a background project save. Snapshot only after that operation settles;
      // keep the full before/after equality assertion on export, including saved timestamp.
      let before=await api('state'),deadline=Date.now()+15000
      while(!before.file.saved&&Date.now()<deadline){assert(!before.file.saveError,before.file.saveError);await new Promise(r=>setTimeout(r,50));before=await api('state')}
      assert(before.file.saved,file+' project autosave did not finish')
      const history=await api('history'),passport=await api('passport')
      const exported=await download('save/original')
      assert(exported.data.equals(d),file+' original export differs')
      assert(exported.name.includes('_original.bin'),file+' download filename')
      const after=await api('state')
      assert.deepEqual(after.file,before.file,file+' original download changed project')
      assert.deepEqual(await api('history'),history,file+' original download changed history')
      assert.deepEqual(await api('passport'),passport,file+' original download changed checksum status')
      assert.equal(after.source,'none')
      if(name==='ms40_0.bin'){
        // The embedded MS40.0 reference presently has two mismatched checksum fields.
        assert.equal(passport.sumsBad,2)
        const normal=(await download('save')).data
        assert(!normal.equals(d),'ordinary save no longer recalculates checksum')
        const cat=await api('catalog'),changed=[]
        for(let i=0;i<d.length;i++)if(d[i]!==normal[i])changed.push(i)
        const sumWidth=s=>({w:4,z:4,q:4,m:8,o:8})[s.kind]||2
        assert(changed.length&&changed.every(i=>cat.sums.some(s=>i>=s.at&&i<s.at+sumWidth(s))), 'ordinary save changed non-checksum bytes')
        assert((await download('save/original')).data.equals(d),'normal export replaced baseline')
      }
    }
    // The route uses the existing loopback authorization guard.
    assert.equal((await fetch(url+'/api/save/original')).status,403)
    const stock=read('firmware/7951/7951.bin')
    await api('open?name=base.bin',stock,true)
    const cal=await api('cal'),cat=await api('catalog')
    const m=cat.maps.find(m=>m.bits===8&&m.addr>=cal.start),original=Buffer.from(cal.data,'hex')[m.addr-cal.start]
    await api('write',{addr:m.addr,expected:Buffer.from([original]).toString('hex'),next:Buffer.from([original^1]).toString('hex')})
    assert((await download('save/original')).data.equals(stock),'edit changed original export')
    assert(!(await download('save')).data.equals(stock),'edit test did not change regular export')
    await api('undo',{})
    assert((await download('save/original')).data.equals(stock),'undo changed baseline')
    console.log('PASS original image export: '+paths.length+' embedded files, invalid checksum preserved, normal save unchanged, offline edit/undo, history, authorization guard')
  }finally{srv.kill()}
})().catch(e=>{console.error('FAIL',e);process.exit(1)})
