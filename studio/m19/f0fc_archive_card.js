'use strict';
const F0FCArchiveCard=(()=>{
 const D=__COMPILED_F0FC_ARCHIVE__;
 const line=x=>x.source_member+' : строка '+x.source_line+' · SHA-256 '+x.source_sha256;
 const read=x=> 'PC '+x.row.pc.toUpperCase()+' · seq '+x.row.seq+' · t'+x.row.tick+
    ' · '+x.row.cpu_addr.toUpperCase()+' RAW '+x.row.value_raw+' · '+line(x);
 const step=(s,role)=>role+' · PC '+s.row.pc.toUpperCase()+' · t'+s.row.tick_before+' · '+line(s);
 function show(){
   const a=D.actual,x=D.native_rows,p=D.pins;
   return [
    'M10 · архивное доказательство. Оригинальная B25, только чтение. Это не новый запуск.',
    'F0FC #27 · тело F11C, слот F904 · PC 9A52 → дескриптор 8228 → F0FC.',
    'F13A [2,6] с нуля: узел CD33 / D2=92; вызов 132 при CD33 / D2=97. D3=10 не ось этой карты.',
    'Активный вклад F13A 9/14; равный RAW129 в F146 имеет нулевой внешний вес и не заменяет F13A.',
    ...x.cells.map(read),
    '36A2: R48 Q8.8 '+a.R48_q8+'.',...x.q8.map(read),
    step(x.steps[0],'Беззнаковое произведение '+a.product_9a55_raw),
    step(x.steps[1],'Нормализация '+a.normalized_9a59_raw),
    '9B9A: исходные два байта 44D4/44D5 собраны в RAW '+a['44d4_raw']+'. Атомарность не заявлена.',
    ...x.final_sink.map(read),
    'Мера физической величины UNKNOWN. Архив не разрешает запись и не содержит опыта B или доказательства возврата.',
    'ROM SHA-256 '+p.rom,'Mask SHA-256 '+p.mask,'Worker SHA-256 '+p.worker,'Лента SHA-256 '+p.tape,
    'Исходный архив '+D.run_id+' · ZIP SHA-256 '+D.source_zip_sha256,'Квитанция SHA-256 '+D.receipt_sha256
   ].join('\n\n');
 }
 return Object.freeze({show});
})();
