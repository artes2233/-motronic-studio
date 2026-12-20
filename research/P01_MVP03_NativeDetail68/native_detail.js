'use strict';
// P01 native detail: exact pinned archive, no generic projection or VM execution.
const NativeDetail=(()=>{
const P=Object.freeze({gzip:'9bf079ed67556093ad3619f626bf32222f827ad964e576e3d360f5f64d579091',gzipBytes:4147609,uncompressedBytes:160298829,events:146739,run:'MVP-ADC-ABA-observer01',observer:'1720338d44a22ca6d3a4be1c97b276396f41001020621196c1f6e24d9a955470',source:'500f7b7acfc50fabc7f4dc3598d88916b7b283607549f53f3689fd10f55dff30',manifest:'73c4f04d0f695bbc847e55b26a0a04e7ac2f5ee4fb201502782d4d1fe016c36e',rom:'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',mask:'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',journal:'27f1f5063f2ac5e9f93ea98c6bd1c46d208422ff46a7809a1403586272cb89af'});
const members=Object.freeze({
'observed/adc_lifecycle.csv':{sha:'6706fde5730e2ef28860e54e68769617ee306c8453d71319ee03ffdf7a622cba',bytes:885414},
'observed/adc_ram_access.csv':{sha:'6b3b50710b87022414242a948540c19c6281417a39d894999497c6918b811096',bytes:159121},
'observed/adc_result_reads.csv':{sha:'3b19f88c1e7a2ef548a5034aa8029827773deb55df4a3c6be63fbf668f0b9b31',bytes:3230972}});
const need=(c,m)=>{if(!c)throw Error(m);};
const core=typeof M405==='undefined'?require('./core.js'):M405;
const keys=['seq','cycle','pc','kind','address_hex','value','aux'];
const anchors=Object.freeze([
[48829,'12M • применение ADC0'],[48838,'12M • выборка'],[48848,'12M • завершение ADC'],[48850,'12M • чтение регистра'],[49023,'12M • запись 457C'],[49025,'12M • запись R8C'],[49031,'12M • чтение R8C'],[49261,'12M • чтение 457C'],
[97688,'24M • применение ADC0'],[97699,'24M • выборка'],[97709,'24M • завершение ADC'],[97711,'24M • чтение регистра'],[97880,'24M • запись 457C'],[97882,'24M • запись R8C'],[97884,'24M • чтение R8C'],[98114,'24M • чтение 457C']]);
async function readExact(file,size,sha){
need(file&&file.size===size,'Неверный размер закреплённого файла');
const bytes=new Uint8Array(await file.arrayBuffer());
need(bytes.length===size&&await core.sha(bytes)===sha,'SHA-256 не совпадает');
return bytes;
}
// Object owns a private immutable Blob created from verified bytes, not the caller's file.
async function open(file){
const blob=new Blob([await readExact(file,P.gzipBytes,P.gzip)]);
need(typeof DecompressionStream==='function','DecompressionStream gzip недоступен; импорт не поддерживается');
return Object.freeze({async at(seq,cancel=()=>false){
need(Number.isSafeInteger(seq)&&seq>=1&&seq<=P.events,'seq вне диапазона 1…146739');
const reader=blob.stream().pipeThrough(new DecompressionStream('gzip')).getReader();
const dec=new TextDecoder('utf-8',{fatal:true});
let n=0,total=0,tail='',target=null,prev=null,next=null;
function line(s){
 if(!s)return;
 n++;
 if(n===seq-1)prev=s;
 if(n===seq)target=s;
 if(n===seq+1)next=s;
}
try {
 for(;;){
 need(!cancel(),'Отменено');
 const {done,value}=await reader.read();
 need(!cancel(),'Отменено');
 if(done){tail+=dec.decode();need(!tail,'Незавершённый JSONL');break;}
 total+=value.length;need(total<=P.uncompressedBytes,'Лимит распаковки');
 const lines=(tail+dec.decode(value,{stream:true})).split('\n');
 tail=lines.pop();need(tail.length<4096,'Слишком длинная строка');
 for(const s of lines){line(s);if(next!==null)break;}
 if(next!==null)break;
 }
 need(target!==null,'seq не найден');
 const event=parseRow(target,seq);
 let partner=null,partnerLine=null;
 if(event.partner_seq!==undefined){
 need(event.partner_seq===seq-1||event.partner_seq===seq+1,'Некорректный seq пары');
 partnerLine=event.partner_seq<seq?prev:next;
 need(partnerLine!==null,'Нет второго байта');
 partner=parseRow(partnerLine,event.partner_seq);
 need(partner.partner_seq===event.seq&&partner.pair_status===event.pair_status&&partner.native_kind===event.native_kind,'Неполная пара');
 }
 return Object.freeze({event,partner,line:target,partnerLine,scope:'EXACT_PINNED_ARCHIVED_EVENT; NOT_NEW_VM; NO_CROSS_REPLAY'});
 }finally{try{await reader.cancel();}catch{}reader.releaseLock();}
}});
}
function parseRow(line,seq){
need(typeof line==='string'&&line.length<4096,'Недопустимая строка');
const r=JSON.parse(line);
need(r.seq===seq&&r.run_id===P.run&&r.observer_archive_sha256===P.observer&&r.source_archive_sha256===P.source&&r.source_manifest_sha256===P.manifest&&r.rom_sha256===P.rom&&r.mask_sha256===P.mask&&r.scenario_sha256===null&&r.time_basis==='MODEL_CYCLES','Нет точной идентичности');
need(Object.hasOwn(members,r.source_member)&&members[r.source_member].sha===r.source_member_sha256,'Неизвестный источник');
need(r.raw&&r.raw.seq===String(seq)&&r.raw.cycle===String(r.cycles)&&r.raw.pc===r.pc_hex&&r.raw.kind===r.native_kind&&r.raw.address_hex===r.address_hex&&r.raw.value===String(r.value_raw)&&r.raw.aux===r.aux_raw,'RAW не совпадает');
return r;
}
// The user can independently check the actual source line, not only derived JSONL.
async function verifySource(file,result){
need(result?.event,'Сначала выберите событие');
const r=result.event, pin=members[r.source_member];
need(pin&&r.source_member_sha256===pin.sha,'Неизвестный CSV');
const bytes=await readExact(file,pin.bytes,pin.sha);
const lines=new TextDecoder('utf-8',{fatal:true}).decode(bytes).split(/\r?\n/);
need(lines[0]===keys.join(';'),'Неверный заголовок CSV');
const rows=[r,...(result.partner?[result.partner]:[])];
for(const e of rows){
 need(e.source_member===r.source_member&&e.source_member_sha256===pin.sha&&lines[e.source_line-1]===keys.map(k=>e.raw[k]).join(';'),'Исходная строка не совпадает');
}
return Object.freeze({member:r.source_member,sha256:pin.sha,lines:rows.map(e=>({seq:e.seq,source_line:e.source_line,raw_line:lines[e.source_line-1]})),status:'VERIFIED_HOST_EXACT_SOURCE_LINE'});
}
function exportLines(result){need(result?.line,'Нет события');return (result.partnerLine? (result.partner.seq<result.event.seq?[result.partnerLine,result.line]:[result.line,result.partnerLine]):[result.line]).join('\n')+'\n';}
return {P,members,anchors,open,verifySource,exportLines};
})();
if(typeof module==='object'&&module.exports)module.exports=NativeDetail;
