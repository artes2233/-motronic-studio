'use strict';
const MotronicMap=(()=>{
 const ORDER='axis0_outer_axis1_inner';
 const names={b20:'B20',b25:'B25',cfaf:'CFAF'};
 const sha={b20:'e211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44',
   b25:'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
   cfaf:'7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35'};
 const is=(v,lo,hi)=>Number.isInteger(v)&&v>=lo&&v<=hi;
 const hex=(n,width=4)=>'0x'+n.toString(16).toUpperCase().padStart(width,'0');
 function cell(m,r,c){
   const [x,y]=m.axis_counts;
   if(m.body_order!==ORDER||!is(r,0,m.axes.length===1?0:x-1)||!is(c,0,(y||x)-1))
      throw Error('Ошибка ориентации или индекса карты');
   const offset=m.axes.length===1?c:r*y+c;
   return {value:m.cells_raw_u8[offset],offset,cpu:m.body_cpu+offset,file:m.body_file+offset};
 }
 function validate(data){
   if(data.schema!=='motronic405-map-preview/v1'||data.physical_units!==null||data.write_capability!==false||
      Object.keys(data.variants).sort().join(',')!=='b20,b25,cfaf')throw Error('Неверная схема каталога');
   const hexSha=s=>typeof s==='string'&&/^[0-9a-f]{64}$/.test(s);
   if(!hexSha(data.kb42_sqlite_sha256))throw Error('Неверный источник каталога');
   for(const v of Object.keys(names)){
     const x=data.variants[v], ids=new Set();
     if(x.rom_sha256!==sha[v]||x.factory_authenticated!==false||!hexSha(x.axis_witness_sha256)||
        typeof x.source_name!=='string'||x.map_previews.length!==14)throw Error('Неверный вариант ROM');
     for(const m of x.map_previews){
       if(!is(m.id,0,65535)||ids.has(m.id)||!['string'].includes(typeof m.key)||typeof m.label_scope!=='string'||
          !Array.isArray(m.axes)||![1,2].includes(m.axes.length)||m.axis_counts.length!==m.axes.length||
          !m.axis_counts.every(z=>is(z,1,255))||m.body_order!==ORDER||!hexSha(m.body_sha256)||
          m.body_cpu-m.body_file!==32768||m.header_cpu-m.header_file!==32768||
          !is(m.body_cpu,32768,65535)||!is(m.header_cpu,32768,m.body_cpu))
          throw Error('Неверный дескриптор карты');
       ids.add(m.id);
       const n=m.axis_counts.reduce((p,z)=>p*z,1);
       if(!Array.isArray(m.cells_raw_u8)||m.cells_raw_u8.length!==n||m.body_cpu+n>65536||
          !m.cells_raw_u8.every(z=>is(z,0,255)))throw Error('Неверное тело карты');
       for(let i=0;i<m.axes.length;i++){
         const a=m.axes[i];
         if(!is(a.register_raw_u8,0,255)||a.header_cpu-a.header_file!==32768||
            !is(a.header_cpu,m.header_cpu,m.body_cpu-1)||a.knots_raw_u8.length!==m.axis_counts[i]||
            !a.knots_raw_u8.every(z=>is(z,0,255)))throw Error('Неверная сырая ось');
       }
       for(const d of m.descriptors)if(d.cpu-d.file!==32768||!is(d.cpu,32768,65535)||
           !is(d.raw_u16le,0,65535)||!is(d.pointer_slot_cpu,0,65535))throw Error('Неверная запись указателя');
     }
   }
   return data;
 }
 return {validate,cell,hex,names,sha};
})();
if(typeof module==='object'&&module.exports)module.exports=MotronicMap;
if(typeof document!=='undefined'){
 const e=id=>document.getElementById(id);
 let data=null;
 const option=(value,label)=>new Option(label,value);
 const txt=(id,t)=>{e(id).textContent=t;};
 const th=(r,s,scope)=>{const h=document.createElement('th');h.textContent=s;h.scope=scope;r.append(h);};
 const mhex=MotronicMap.hex;
 function draw(){
   if(!data)return;
   const key=e('map_variant').value,v=data.variants[key],m=v.map_previews.find(x=>String(x.id)===e('map_name').value);
   const bench=e('map_source').dataset.benchSha;
   const match=bench===v.rom_sha256;
   txt('map_match',match?'SHA этого образа совпадает с закреплённым B25 стенда. Это не признак активности карты в текущем прогоне.':
                    'Этот образ не запущен в B25 VM. Ниже только справочные данные выбранного варианта.');
   e('map_match').classList.toggle('alert',!match);
   txt('map_source_name',v.source_name);
   txt('map_sha',v.rom_sha256);
   txt('map_axis_sha',v.axis_witness_sha256);
   if(!m)return;
   const axis=i=>'Ось '+i+' (регистр '+mhex(m.axes[i].register_raw_u8,2)+')';
   const two=m.axes.length===2;
   txt('map_scope',m.label_scope);
   txt('map_pos','Заголовок CPU '+mhex(m.header_cpu)+' / файл '+mhex(m.header_file)+
       '; тело CPU '+mhex(m.body_cpu)+' / файл '+mhex(m.body_file)+'.');
   txt('map_body_sha',m.body_sha256);
   const desc=m.descriptors.map(d=>'CPU '+mhex(d.cpu)+' / файл '+mhex(d.file)+
       ': raw LE '+mhex(d.raw_u16le)+'; слот указателя CPU '+mhex(d.pointer_slot_cpu));
   txt('map_desc',desc.join('\n'));
   txt('map_orientation',two?axis(0)+': строки; '+axis(1)+': столбцы. Порядок байтов: сначала вся строка, затем следующая.':
      axis(0)+': столбцы; карта одномерная.');
   const table=e('map_table');table.replaceChildren();
   const top=table.createTHead().insertRow();
   th(top,two?'Ось 0 ↓ / Ось 1 →':'Ось 0 →','col');
   for(const z of m.axes[two?1:0].knots_raw_u8)th(top,String(z),'col');
   const min=Math.min(...m.cells_raw_u8),max=Math.max(...m.cells_raw_u8),body=table.createTBody();
   for(let i=0;i<(two?m.axis_counts[0]:1);i++){
     const r=body.insertRow();th(r,two?String(m.axes[0].knots_raw_u8[i]):'RAW u8','row');
     for(let j=0;j<(two?m.axis_counts[1]:m.axis_counts[0]);j++){
       const d=MotronicMap.cell(m,i,j),td=r.insertCell(),rel=(d.value-min)/Math.max(1,max-min);
       td.textContent=String(d.value);
       td.title='Байт '+mhex(d.value,2)+' · CPU '+mhex(d.cpu)+' · файл '+mhex(d.file)+' · смещение '+d.offset;
       td.style.backgroundColor='hsl('+Math.round(213-166*rel)+' 54% 28%)';
     }
   }
   txt('map_legend','Цвет внутри этой карты: минимум '+min+', максимум '+max+'. Это сырые байты; цвета разных карт несопоставимы.');
 }
 function variants(){
   const s=e('map_name'),v=data.variants[e('map_variant').value],prev=s.value;
   s.replaceChildren(...v.map_previews.map(m=>option(String(m.id),m.id+' · '+m.key)));
   if(v.map_previews.some(m=>String(m.id)===prev))s.value=prev;
   draw();
 }
 e('map_variant').onchange=variants;e('map_name').onchange=draw;
 e('map_load').onclick=async()=>{
   const button=e('map_load');button.disabled=true;
   try{
     const r=await fetch('/api/maps',{method:'GET',mode:'same-origin',credentials:'omit'});
     if(!r.ok)throw Error('Каталог не выдан локальным стендом.');
     data=MotronicMap.validate(await r.json());
     txt('map_kb',data.kb42_sqlite_sha256);
     e('map_variant').replaceChildren(...Object.entries(MotronicMap.names).map(([k,label])=>option(k,label)));
     e('map_variant').value='b25';
     e('map_variant').disabled=e('map_name').disabled=false;
     variants();
   }catch(ex){txt('map_match',ex.message);button.disabled=false;}
 };
}
