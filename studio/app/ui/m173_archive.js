'use strict'
// Offline archive visualization: no native execution, transport, or live tracking.
// The embedded metadata describes a user-provided archive; it is not a signature.
const m173Archive=(()=>{
  const WINDOW=40000,LIMIT=2000000,MAX_BYTES=4000000
  const fail=()=>{throw Error('Неверный или неполный архив MOVC1.')}
  const integer=(x,min,max)=>Number.isSafeInteger(x)&&x>=min&&x<=max
  function decode(text,catalog,sha){
    if(typeof text!=='string'||text.length>MAX_BYTES)fail()
    let a;try{a=JSON.parse(text)}catch{fail()}
    if(!a||a.format!=='motronic-movc-archive-v1'||a.source!=='CPU_MOVC_ARCHIVE'||a.block!=='m17_660'||
      a.tickUnit!=='cpu-cycle-index'||typeof a.sha256!=='string'||! /^[0-9a-f]{64}$/.test(a.sha256)||
      a.sha256!==sha||typeof a.run!=='string'||! /^[0-9a-f]{32}$/.test(a.run)||typeof a.trace!=='string')
      throw Error('Архив не относится к открытому BIN или источник/единицы не определены.')
    const [header,...lines]=a.trace.trim().split(/\r?\n/),h=/^MOVC1 (\d+) (\d+)$/.exec(header)
    // Legacy optional shaft summary is checked structurally but never displayed as engine evidence.
    if(lines.at(-1)?.startsWith('SHAFT ')){
      const t=/^SHAFT (\d+) (\d+) (\d+) (\d+) (\d+)$/.exec(lines.pop())
      if(!t||!t.slice(1).map(Number).every(v=>integer(v,0,Number.MAX_SAFE_INTEGER)))fail()
    }
    if(!h||!integer(+h[1],LIMIT,LIMIT+10)||+h[2]!==lines.length||lines.length>100000)fail()
    const byAddress=new Map,used=new Map,rows=[],sites=new Map,ids=new Set
    for(const m of catalog){
      if(m.bits!==8||!integer(m.addr,0x42a0,0x655f)||!integer(m.rows,1,256)||!integer(m.cols,1,256)||m.addr+m.rows*m.cols>0x6560||ids.has(m.id))fail()
      ids.add(m.id)
      for(let i=0;i<m.rows*m.cols;i++){const p=m.addr+i;if(byAddress.has(p))fail();byAddress.set(p,m)}
    }
    let last=-1
    for(const line of lines){
      if(!/^\d+ \d+ \d+$/.test(line))fail()
      const [tick,pc,addr]=line.split(' ').map(Number)
      if(!integer(tick,0,LIMIT-1)||tick<=last||!integer(pc,0,65535)||!integer(addr,0x42a0,0x655f))fail()
      last=tick
      const e={tick,pc,addr,m:byAddress.get(addr),slot:Math.floor(tick/WINDOW)}
      rows.push(e);if(!sites.has(pc))sites.set(pc,[]);sites.get(pc).push(e)
    }
    // Suppress long linear sweeps (even across windows) from highlighting, retain all rows in export.
    for(const site of sites.values())for(let i=0;i<site.length;){
      let j=i+1,delta=site[j]?.addr-site[i].addr
      if(Math.abs(delta)===1)while(j<site.length&&site[j].addr-site[j-1].addr===delta)j++
      if(j-i>=32)for(let k=i;k<j;k++)site[k].scan=true
      i=j
    }
    for(const e of rows)if(e.m&&!e.scan){
      if(!used.has(e.m.id))used.set(e.m.id,[]);used.get(e.m.id).push(e)
    }
    return{sha:a.sha256,run:a.run,source:a.source,rows,used}
  }
  const address=(m,v,r,c)=>m.addr+v.idx(r,c)
  function hits(d,key,slot){
    const result=new Map;for(const e of d?.used.get(key)||[])if(e.slot===slot)result.set(e.addr,(result.get(e.addr)||0)+1)
    return result
  }
  function csv(d){
    const out=['source,provenance,sha256,run,cpu_cycle_index,pc_decimal,rom_address_decimal,map_id,raw_cell_index,linear_scan']
    for(const e of d.rows)out.push([d.source,'USER_IMPORTED_UNVERIFIED',d.sha,d.run,e.tick,e.pc,e.addr,e.m?.id??'',e.m?e.addr-e.m.addr:'',+!!e.scan].join(','))
    return out.join('\r\n')+'\r\n'
  }
  if(typeof document==='undefined')return{decode,address,hits,csv}
  const id=x=>document.getElementById('m173Arc'+x),hex4=x=>'0x'+x.toString(16).toUpperCase().padStart(4,'0')
  let sha=null,revision=null,epoch=0,data=null,extra=null,timer=null,pending=false
  const stop=()=>{clearInterval(timer);timer=null;id('Play').textContent='Обзор'}
  function removeMarks(){for(const t of document.querySelectorAll('#grid td.archive173')){
    t.classList.remove('archive173');t.title=t.dataset.archiveTitle||'';delete t.dataset.archiveTitle
  }}
  function clear(){
    epoch++;stop();data=null;pending=false;id('Status').textContent='';id('Inspect').hidden=true
    id('Maps').replaceChildren();id('Detail').replaceChildren();id('File').value='';removeMarks()
  }
  const allowed=()=>!!sha&&state.source==='none'&&state.file?.block.id==='m17_660'&&state.file.revision===revision
  function reset(c,hasExtra){
    clear();sha=c.block==='m17_660'&&/^[0-9a-f]{64}$/.test(c.m173Sha256||'')?c.m173Sha256:null;revision=c.revision
    extra=hasExtra?{id:'extra-5324',addr:0x5324,rows:1,cols:5,bits:8,title:'Справочная таблица 0x5324'}:null
    id('Panel').hidden=!sha;id('Panel').open=false;id('Open').disabled=!allowed()
  }
  function sync(){if(!allowed()){if(data||pending||id('File').value)clear();id('Open').disabled=true}else id('Open').disabled=false}
  function paint(grid,m,v){
    if(!data||!allowed()||grid.id!=='grid')return
    removeMarks();if(String(m.id)!==id('Maps').value)return
    const h=hits(data,m.id,+id('Window').value)
    for(const t of grid.querySelectorAll('td[data-r]')){
      const a=address(m,v,+t.dataset.r,+t.dataset.c),n=h.get(a)
      if(n){t.dataset.archiveTitle=t.title;t.classList.add('archive173');t.title=hex4(a)+' · архив MOVC: '+n+' чтений; не live'}
    }
  }
  const selected=()=>[...maps,...(extra?[extra]:[])].find(m=>String(m.id)===id('Maps').value)
  function show(){
    if(!data||!allowed())return
    const slot=+id('Window').value,m=selected(),h=m?hits(data,m.id,slot):new Map
    id('Time').textContent=(WINDOW*slot)+'–'+(WINDOW*(slot+1)-1)+' индексов циклов CPU'
    id('Status').textContent='Архив пользователя · не проверен · CPU MOVC · '+data.run+' · '+data.rows.length+' событий / '+data.used.size+' карт'
    id('Detail').replaceChildren(el('div',{textContent:h.size?[...h].map(([a,n])=>hex4(a)+' × '+n).join(', '):'В этом окне нет чтений выбранной карты.'}))
    if(m&&m===extra)for(let i=0;i<5;i++){const a=m.addr+i,n=h.get(a)||0;id('Detail').append(el('button',{textContent:hex4(a)+(n?' × '+n:''),className:n?'archive173':'',onclick:()=>{$('m173Hex').value=a.toString(16);$('m173Addr').open=true;$('m173Find').click()}}))}
    inPane(0,()=>{if(map)paint($('grid'),map,V)})
  }
  function choose(){
    if(!data||!allowed())return
    const m=selected();if(!m)return
    id('Window').value=data.used.get(m.id)[0].slot;if(m!==extra)pick(m);show()
  }
  function bind(){
    id('Open').onclick=()=>id('File').click()
    id('File').onchange=async()=>{
      const f=id('File').files[0];clear();const ticket=epoch
      if(!f||!allowed())return
      pending=true
      try{
        if(f.size>MAX_BYTES)fail()
        const text=await f.text()
        if(ticket!==epoch||!allowed())return
        const d=decode(text,[...maps,...(extra?[extra]:[])],sha)
        data=d;id('Window').value=0;id('Inspect').hidden=false
        for(const [k,list] of data.used)id('Maps').append(el('option',{value:k,textContent:list[0].m.title+' · '+list.length}))
        if(data.used.size)choose();else show()
      }catch(e){if(ticket===epoch){clear();id('Status').textContent=e.message}}finally{if(ticket===epoch)pending=false}
    }
    id('Clear').onclick=clear;id('Maps').onchange=()=>{stop();choose()};id('Window').oninput=()=>{stop();show()}
    id('Play').onclick=()=>{
      if(timer){stop();return}
      id('Window').value=0;show();id('Play').textContent='Пауза'
      timer=setInterval(()=>{if(!data||!allowed()){stop();return}id('Window').value=+id('Window').value+1;show();if(+id('Window').value===49)stop()},150)
    }
    id('CSV').onclick=()=>{
      if(!data||!allowed())return
      const url=URL.createObjectURL(new Blob([csv(data)],{type:'text/csv;charset=utf-8'}))
      el('a',{href:url,download:'MOVC_archive_'+data.run+'.csv'}).click();setTimeout(()=>URL.revokeObjectURL(url),2000)
    }
  }
  return{bind,reset,sync,paint}
})()
if(typeof module!=='undefined')module.exports=m173Archive
