'use strict'
// ROM data reads only. Keep addresses (not row numbers) across view transposition.
const m173=(()=>{
  function decode(text,maps){
    const [header,...lines]=text.trim().split(/\r?\n/),h=/^MOVC1 (\d+) (\d+)$/.exec(header)
    const fail=()=>{throw Error('Неполная или неверная трасса MOVC.')}
    let shaft=null
    if(lines.at(-1)?.startsWith('SHAFT ')){
      const tail=/^SHAFT (\d+) (\d+) (\d+) (\d+) (\d+)$/.exec(lines.pop())
      if(!tail)fail()
      shaft=tail.slice(1).map(Number)
    }
    if(!h||+h[1]<2000000||+h[1]>2000010||+h[2]!==lines.length||lines.length>100000)fail()
    const byAddress=new Map,used=new Map,rows=[],sites=new Map
    for(const m of maps){
      if(m.bits!==8)fail()
      for(let i=0;i<m.rows*m.cols;i++){
        const a=m.addr+i
        if(byAddress.has(a))fail()
        byAddress.set(a,m)
      }
    }
    let last=-1
    for(const line of lines){
      if(!/^\d+ \d+ \d+$/.test(line))fail()
      const [tick,pc,addr]=line.split(' ').map(Number)
      if(tick<=last||tick>=2000000||pc>65535||addr<0x42a0||addr>=0x6560)fail()
      last=tick
      const e={tick,pc,addr,m:byAddress.get(addr),slot:Math.floor(tick/40000)}
      rows.push(e)
      if(!sites.has(pc))sites.set(pc,[])
      sites.get(pc).push(e)
    }
    // Suppress long linear sweeps, including those crossing time windows.
    for(const site of sites.values()){
      for(let i=0;i<site.length;){
        let j=i+1
        const delta=site[j]?.addr-site[i].addr
        if(Math.abs(delta)===1)while(j<site.length&&site[j].addr-site[j-1].addr===delta)j++
        if(j-i>=32)for(let k=i;k<j;k++)site[k].scan=true
        i=j
      }
    }
    for(const e of rows)if(e.m&&!e.scan){
      if(!used.has(e.m))used.set(e.m,[])
      used.get(e.m).push(e)
    }
    return {rows,used,shaft}
  }
  const addr=(m,v,r,c)=>m.addr+v.idx(r,c)
  if(typeof document==='undefined')return {decode,addr}
  const id=x=>document.getElementById(x+'173'),num=x=>'0x'+x.toString(16).toUpperCase()
  let rev=null,epoch=0,data=null,timer=null,inputs=[],pending=false
  const stop=()=>{clearInterval(timer);timer=null;id('play').textContent='Обзор'}
  function clear(){
    ++epoch;stop();data=null;id('status').textContent=''
    id('watch').hidden=id('clear').hidden=true
    id('maps').replaceChildren()
    for(const t of document.querySelectorAll('#grid td.read173')){
      t.classList.remove('read173');t.title=t.dataset.wasTitle||''
    }
  }
  function reset(c){
    clear();rev=null;id('rom').hidden=!c.late
    if(!c.late)return
    rev=c.revision
    const p=c.late,why=[!p.pair&&'маркировка не подтверждена',!p.knownCode&&'код отличается',!p.checksum&&'ошибка суммы'].filter(Boolean)
    id('tag').textContent=[p.title,...why].join(' · ')
    id('run').disabled=!!why.length
    if(!inputs.length)for(let i=0;i<6;i++){
      const box=el('input',{type:'number',min:0,max:255,step:1,value:0,oninput:clear})
      inputs.push(box);id('inputs').append(el('label',{},'АЦП '+i+' ',box))
    }
    id('run').onclick=act(start);id('clear').onclick=clear
    id('rpm').oninput=clear
    id('maps').onchange=()=>{stop();choose()}
    id('slot').oninput=()=>{stop();paint()}
    id('csv').onclick=csv
    id('play').onclick=()=>{
      if(timer){stop();return}
      id('slot').value=0;paint();id('play').textContent='Пауза'
      timer=setInterval(()=>{id('slot').value=+id('slot').value+1;paint();if(+id('slot').value===49)stop()},150)
    }
  }
  function sync(s){
    if(rev!==null&&(data||pending)&&(s.source!=='none'||s.file.revision!==rev||s.file.block.id!=='m17_660'))clear()
  }
  function choose(){
    const m=[...data.used.keys()].find(m=>String(m.id)===id('maps').value)
    if(!m)return
    id('slot').value=data.used.get(m)[0].slot;pick(m);paint()
    document.querySelector('#grid td.read173')?.scrollIntoView({block:'nearest',inline:'nearest'})
  }
  async function start(){
    if(pending||rev===null)return
    const adc=inputs.map(x=>x.valueAsNumber)
    if(adc.some(v=>!Number.isInteger(v)||v<0||v>255))throw Error('Введите целые коды АЦП от 0 до 255.')
    clear();const ticket=epoch;pending=true
    id('status').textContent='Исполнение с момента сброса…'
    try{
      const rpm=id('rpm').valueAsNumber
      if(!Number.isInteger(rpm)||rpm<0||rpm>7000)throw Error('Введите обороты ДПКВ от 0 до 7000.')
      const d=await api('m173/reads',{revision:rev,adc,rpm})
      if(ticket!==epoch||d.revision!==rev)return
      data={...decode(d.trace,maps),run:d.run,adc}
      if(data.shaft?.[0]!==rpm)throw Error('Нет подтверждения входа ДПКВ в этом прогоне.')
      id('clear').hidden=id('watch').hidden=false
      for(const [m,events] of data.used)id('maps').append(el('option',{textContent:m.title+' · '+events.length,value:m.id}))
      if(data.used.size)choose()
      else paint()
    }catch(e){if(ticket===epoch){clear();id('status').textContent=e.message}}
    finally{pending=false}
  }
  function paint(){
    if(!data)return
    inPane(0,()=>{
      const slot=+id('slot').value,read=data.used.get(map)||[],hits=new Map
      for(const e of read)if(e.slot===slot)hits.set(e.addr,(hits.get(e.addr)||0)+1)
      id('maps').value=String(map.id)
      id('time').textContent=(40*slot)+'–'+(40*slot+40)+' мс'
      for(const t of $('grid').querySelectorAll('td[data-r]')){
        const a=addr(map,V,+t.dataset.r,+t.dataset.c),n=hits.get(a)
        if(!t.classList.contains('read173'))t.dataset.wasTitle=t.title
        t.classList.toggle('read173',!!n)
        t.title=n?num(a)+' · чтений '+n:t.dataset.wasTitle
      }
      id('status').textContent='Модель CPU при заданных входах · карт '+data.used.size+
        ' · '+(hits.size?[...hits.keys()].map(num).join(', '):read.length?'В этом окне чтений нет':'Карта не читалась')+
        (data.shaft?' · фронтов ДПКВ '+data.shaft[1]+' · полных импульсов P1.2 / P1.3 / P1.5 за прогон '+data.shaft.slice(2).join(' / '):'')
    })
  }
  function csv(){
    if(!data)return
    const lines=['run,cycle,pc,address,map_id,index,scan,adc0,adc1,adc2,adc3,adc4,adc5,shaft_rpm_input,shaft_edges_total,p12_low_pulses_total,p13_low_pulses_total,p15_low_pulses_total']
    for(const e of data.rows)lines.push([data.run,e.tick,e.pc,e.addr,e.m?.id??'',e.m?e.addr-e.m.addr:'',+!!e.scan,...data.adc,...(data.shaft||[])].join(','))
    const href=URL.createObjectURL(new Blob([lines.join('\r\n')],{type:'text/csv'}))
    el('a',{href,download:'MOVC_'+data.run+'.csv'}).click()
    setTimeout(()=>URL.revokeObjectURL(href),2000)
  }
  return {reset,sync,paint}
})()
if(typeof module!=='undefined')module.exports=m173
