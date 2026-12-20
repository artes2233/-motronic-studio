'use strict';
const ExperimentEvidence=(()=>{
 const data=__COMPILED_F8CA_ARCHIVED_EVIDENCE__;
 const fixed=Object.freeze({
   F20A:Object.freeze({id:'F20A',tag:'B25_7951_F20A_CALL33_VM_ONLY',index:33,header:'F20A',body:'F21B',slot:'F910'}),
   F8CA:Object.freeze({id:'F8CA',tag:'ARCHIVED_MODEL_EVIDENCE_ONLY',index:99,header:'F8C4',body:'F8CA',slot:'F994'})
 });
 function descriptor(id){return Object.hasOwn(fixed,id)?fixed[id]:null;}
 function bound(d,sel){
   return !!(d&&sel&&sel.rom_sha256===data.pins.rom&&sel.mask_sha256===data.pins.mask&&
      sel.map_id===data.pins.rom+':'+d.index&&sel.header_cpu===d.header&&sel.body_cpu===d.body&&sel.slot_cpu===d.slot);
 }
 const part=(x)=>x.source_member+' : строка '+x.source_line+' · SHA-256 '+x.source_sha256;
 function show(){
   const labels=['A · архивный контроль','B · архивный опыт','B после снятия представления · тот же архивный B'];
   return [
    'АРХИВ · квалифицированное доказательство VM, не новый запуск.',
    'B25 7951 · F8C4 / слот F994 / дескриптор 82CA · use-site PC 935B.',
    'Только F8CA [0,0], ось C9=3, вызов 3. Соседний F8CB RAW 37 не является целью.',
    'ROM SHA-256 '+data.pins.rom,'Mask SHA-256 '+data.pins.mask,'Worker SHA-256 '+data.pins.worker,
    'Сценарий SHA-256 '+data.pins.scenario,'Лента SHA-256 '+data.pins.tape,
    ...data.phases.map((p,i)=>[
      labels[i]+' · '+p.run_id,'Вызов '+p.call+' · PC 36F0 · seq '+p.read.row.seq+
        ' · модельный такт '+p.read.row.cycle+' · F8CA RAW '+p.cell_raw,
      'R54 Q8.8 '+p.r54_q8_8+' · BCF7 Q8.8 '+p.normalized_q8_8+' · W4526 RAW '+p.filter_w4526_u32,
      part(p.read), part(p.publish),part(p.filter_word_byte_writes[0]),part(p.filter_word_byte_writes[2])
    ].join('\n')),
    'Установка представления t'+data.markers[0].row.cycle+' / снятие t'+data.markers[1].row.cycle+' MODEL_CYCLES.',
    part(data.markers[1]),
    'После снятия чтение снова RAW 37 и R54 Q8.8 снова 9472, но W4526: '+data.stock_later_filter_w4526_u32+
      ' (архивный A) / '+data.phases[2].filter_w4526_u32+' (архивный B). Это не откат состояния.',
    'В ROM VM изменено 0 байтов; физических единиц, разрешения записи или связи с ЭБУ нет.',
    'Архив квалификации SHA-256 '+data.qualification_zip_sha256,
    'Квитанция SHA-256 '+data.receipt_sha256
   ].join('\n\n');
 }
 return Object.freeze({descriptor,bound,show});
})();
