// BEGIN M19: sealed archived diagnostic evidence only. No fetch/write/start/transport path.
;(()=>{
'use strict';
const viewText=/*__M19_VIEW_LITERAL__*/null;
const viewSHA='__M19_VIEW_SHA__';
const pins=Object.freeze({
  245496:Object.freeze({sha:'bd7e0bd23d7110a55ba4224cd8a6824000d0467b4db3ad25dc1c6d6789f003ec',name:'отчёт M17'}),
  233050:Object.freeze({sha:'43b3c3e3ae93dfbde05b0ede872aa1466be9cc0d9bb6531b4cee53dcc3bad3b1',name:'сырая проекция M17'})
});
const expected=Object.freeze({'a6_400_b25':[400,'0.50000',26926792,26433790,6822],
 'a0_400_b25':[777,'0.97125',26918334,26434796,6822],
 'a6_800_b25':[800,'1.00000',26765144,26275426,6782]});
const reportSHA='58fc44beee592bdf8ab0ff1bf955784b85760f410c0b1ecbccb51bfc98360c14';
const dot47='88adde566b8d8a495d6427390215585cb8776fa06abbc866818d1d6a90c23168';
const profile='bosch_0261200405_7951_b25_dme31_normal';
const rom='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822';
const mask='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8';
const prg='e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b';
const $=id=>document.getElementById(id);
const f=$('m19ArchiveFile'), status=$('m19ArchiveStatus'), cards=$('m19ArchiveCards'), close=$('m19ArchiveClear');
if(!f||!status||!cards||!close)return;
let generation=0;
const int=n=>Number.isSafeInteger(n)&&n>0;
const check=(ok,why)=>{if(!ok)throw new Error(why);};
const set=s=>{status.textContent=s;};
const fallback='Открыт другой режим. Карточки архива сняты; свежий журнал не изменён.';
const reset=(msg)=>{
  generation++;
  cards.replaceChildren();
  cards.hidden=true;
  close.disabled=true;
  f.value='';
  if(msg)set(msg);
};
function view(){
 const v=JSON.parse(viewText);
 check(v.schema==='motronic405-m19-native-adc6-panel.v1'&&v.source_mode==='ARCHIVED_STOCK_VM_ONLY'&&
       v.report_sha256===reportSHA&&v.release_sha256===pins[245496].sha&&v.projection_sha256===pins[233050].sha&&
       v.dot47_sha256===dot47&&v.profile===profile&&v.rom_sha256===rom&&v.mask_sha256===mask&&
       v.prg_sha256===prg&&v.fresh===false&&v.physical===false&&v.write_enabled===false&&
       v.transport_enabled===false&&Array.isArray(v.cases)&&v.cases.length===3,'VIEW_IDENTITY');
 for(let i=0;i<v.cases.length;i++){
  const c=v.cases[i], id=Object.keys(expected)[i], ref=expected[id];
  check(c.id===id&&c.epoch===1&&c.raw10===ref[0]&&c.display_v===ref[1]&&c.response_cycle===ref[2]&&
        c.conversion_cycle===ref[3]&&c.adc_conversion_line===ref[4]&&c.request_hex==='040e080603'&&
        c.reply_hex==='050ffb'+ref[0].toString(16).padStart(4,'0')+'03'&&
        c.wire_lines.join(',')==='83,84,85,86,87,88'&&c.snapshot_line===8&&
        Array.isArray(c.native_serial_lines)&&c.native_serial_lines.length===6&&c.native_serial_lines.every(int)&&
        c.adc_pc==='2B83'&&c.serial_pc==='23E8'&&int(c.adc_native_line)&&
        c.clock==='DOT47_MODEL_CYCLES_NO_WALL_TIME'&&c.quality.join(',')==='DIOLUM_DME31_DISPLAY_ONLY,PHYSICAL_TRANSFER_UNVERIFIED',
        'VIEW_CASE_IDENTITY');
 }
 return v;
}
const dom=(tag,txt)=>{
 const e=document.createElement(tag);
 if(txt!==undefined)e.textContent=txt;
 return e;
};
const hexbytes=s=>s.match(/../g).join(' ').toUpperCase();
function asCard(c,accepted){
 const card=dom('article');
 card.className='notice';
 const label=dom('h4','Архив B25 · '+c.id);
 const raw=dom('p','RAW10: '+c.raw10+' · '+c.display_v.replace('.',',')+' В (шкала DIOLUM DME31)');
 const origin=dom('p','DOT47 / '+c.id+' · архивная эпоха '+c.epoch+' · '+c.response_cycle.toLocaleString('ru-RU')+' модельных тактов');
 const frames=dom('pre','Запрос: '+hexbytes(c.request_hex)+'\nОтвет:  '+hexbytes(c.reply_hex));
 const quality=dom('p','Модельный архив. Физическое напряжение, λ и AFR не определены. Не свежая диагностика.');
 const detail=dom('details'), sum=dom('summary','Точные источники и SHA-256');
 const rawsrc=dom('pre',[
   'Вход: '+accepted.name+' · SHA-256 '+accepted.sha,
   'Отчёт M17: '+reportSHA,
   'Исходный DOT47: '+dot47,
   'Профиль: '+profile,
   'ROM: '+rom,'Маска: '+mask,'PRG: '+prg,
   'coord47/'+c.id+'/snapshot_read.csv · строка '+c.snapshot_line,
   'coord47/'+c.id+'/wire.csv · строки '+c.wire_lines.join(', '),
   'coord47/'+c.id+'/adc_conversions.csv · строка '+c.adc_conversion_line+' · PC '+c.adc_pc+' · такт '+c.conversion_cycle,
   'coord47/'+c.id+'/adc_native.csv · строка '+c.adc_native_line,
   'coord47/'+c.id+'/serial.csv · строки '+c.native_serial_lines.join(', ')+' · PC '+c.serial_pc,
   'Качество: '+c.quality.join(' / '),
   'Часы: '+c.clock
 ].join('\n'));
 detail.append(sum,rawsrc);
 card.append(label,raw,origin,frames,quality,detail);
 return card;
}
f.onchange=async()=>{
 const file=f.files?.[0];reset(file?'Проверка полного SHA-256…':'Файл не выбран.');
 const own=generation;
 if(!file)return;
 const pin=pins[file.size];
 if(!Number.isSafeInteger(file.size)||!pin||typeof file.arrayBuffer!=='function'){
  set('Отклонено: размер не соответствует принятому M17.');return;
 }
 let why='SHA архива не совпал с принятым M17.';
 try{
  const b=new Uint8Array(await file.arrayBuffer());
  if(own!==generation)return;
  check(b.byteLength===file.size,'FILE_SIZE');
  const digest=await M405.sha(b);
  if(own!==generation)return;
  check(digest===pin.sha,'FILE_SHA');
  why='SHA-256 встроенной проекции M17 не совпала; ничего не показано.';
  const embedded=await M405.sha(new TextEncoder().encode(viewText));
  if(own!==generation)return;
  check(embedded===viewSHA,'VIEW_SHA');
  const v=view();
  cards.replaceChildren(...v.cases.map(c=>asCard(c,pin)));
  cards.hidden=false;close.disabled=false;
  set('Проверено: три отдельные архивные карточки. Это не новый прогон VM.');
 }catch(_){
  if(own===generation)set('Отклонено: '+why);
 }
};
close.onclick=()=>reset('Архив снят. Можно открыть точный ZIP M17 заново.');
for(const e of ['m405-stock-starting','m405-lesson-starting','m405-pause-starting','m405-archive-selected'])
 window.addEventListener(e,()=>reset(fallback));
for(const e of ['m405-native-profile','m405-scenario-configured'])
 document.addEventListener(e,()=>reset(fallback));
// No receive of an ADC6 value from any live series. Choosing M17 has no side effects on VM ownership.
})();
// END M19
