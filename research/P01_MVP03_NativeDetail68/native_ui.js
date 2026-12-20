'use strict';
(()=>{
const $=id=>document.getElementById(id);
let archive=null,result=null,loadId=0,queryId=0,sourceId=0;
function s(id,x){$(id).textContent=x;}
function clearResult(){queryId++;sourceId++;result=null;$('nativeExport').disabled=true;$('nativeSource').disabled=true;$('nativePrev').disabled=true;$('nativeNext').disabled=true;$('nativeSource').value='';for(const k of ['nativeDetail','nativePair','nativeSourceStatus','nativeSourceRows'])s(k,'');}
function clearAll(){archive=null;clearResult();$('nativeGo').disabled=true;$('nativeAnchor').disabled=true;$('nativeAnchor').value='';}
function fmt(r){return [
'seq '+r.seq+'  ·  такт '+r.cycles+' MODEL_CYCLES',
'Событие: '+r.stage+' ('+r.native_kind+')  ·  PC '+r.pc_hex.toUpperCase(),
'Адрес (native): '+r.address_hex.toUpperCase()+'  ·  RAW '+r.value_raw+'  ·  aux '+r.aux_raw,
'Прогон: '+r.run_id,'ROM: '+r.rom_sha256,'Mask: '+r.mask_sha256,
'Архив прогона: '+r.source_archive_sha256,'Архив наблюдателя: '+r.observer_archive_sha256,
'Сценарий: UNKNOWN (SHA не предоставлен)','Источник: '+r.source_member+' : строка '+r.source_line,
'SHA исходного CSV: '+r.source_member_sha256,
'Статус: архивная запись; причина / возраст последнего изменения UNKNOWN'
].join('\n');}
async function go(){
clearResult();if(!archive)return;
const token=queryId, a=archive;const seq=Number($('nativeSeq').value);
s('nativeStatus','Поиск исходного seq…');
try{
 const next=await a.at(seq,()=>token!==queryId||a!==archive);
 if(token!==queryId||a!==archive)return;
 result=next;const r=next.event,p=next.partner;
 s('nativeDetail',fmt(r));s('nativePair',p?['Пара: '+r.pair_status,'Атомарность: UNKNOWN','Второй байт: seq '+p.seq+' · такт '+p.cycles+' · PC '+p.pc_hex.toUpperCase()+' · адрес '+p.address_hex.toUpperCase()+' · RAW '+p.value_raw,
 'Байты LE: '+r.raw_bytes_le.join(', '),'Интерпретация пары: '+(r.word_le_u16===null?'UNKNOWN (не слово)':r.word_le_u16+' RAW (не доказана атомарность)'),'Источник второго байта: '+p.source_member+' : '+p.source_line].join('\n'):'Без подтверждённой пары; ширина слова не выводится.');
 s('nativeStatus','Закреплённый архив SHA проверен. Показано точное событие, не новый запуск VM.');
 $('nativeExport').disabled=false;$('nativeSource').disabled=false;$('nativePrev').disabled=seq===1;$('nativeNext').disabled=seq===NativeDetail.P.events;
 s('nativeSourceStatus','Для сверки строки выберите '+r.source_member.split('/').at(-1)+' из исходного архива.');
}catch(e){if(token===queryId&&a===archive)s('nativeStatus','Отклонено: '+e.message);}
}
$('nativeFile').onchange=async()=>{const token=++loadId;clearAll();s('nativeStatus','Проверка точного gzip SHA…');try{
 const a=await NativeDetail.open($('nativeFile').files[0]);if(token!==loadId)return;
 archive=a;$('nativeGo').disabled=false;$('nativeAnchor').disabled=false;s('nativeStatus','Совпадает с принятым архивом: 146739 событий. Выберите seq; журнал выше не затронут.');
}catch(e){if(token===loadId)s('nativeStatus','Отклонено: '+e.message);}};
$('nativeGo').onclick=go;
$('nativeSeq').oninput=()=>{clearResult();if(archive)s('nativeStatus','seq изменён; нажмите «Показать».');};
$('nativeAnchor').onchange=()=>{if($('nativeAnchor').value){$('nativeSeq').value=$('nativeAnchor').value;return go();}};
$('nativePrev').onclick=()=>{if(result){$('nativeSeq').value=result.event.seq-1;return go();}};
$('nativeNext').onclick=()=>{if(result){$('nativeSeq').value=result.event.seq+1;return go();}};
$('nativeSource').onchange=async()=>{const id=++sourceId,r=result;s('nativeSourceRows','');if(!r)return;s('nativeSourceStatus','Проверка исходного CSV…');try{
 const v=await NativeDetail.verifySource($('nativeSource').files[0],r);
 if(id!==sourceId||r!==result)return;s('nativeSourceStatus',v.status+' · SHA '+v.sha256);
 s('nativeSourceRows',v.lines.map(x=>'seq '+x.seq+' / строка '+x.source_line+'\n'+x.raw_line).join('\n'));
}catch(e){if(id===sourceId&&r===result)s('nativeSourceStatus','Отклонено: '+e.message);}};
$('nativeExport').onclick=()=>{if(!result)return;const a=document.createElement('a'),url=URL.createObjectURL(new Blob([NativeDetail.exportLines(result)],{type:'application/jsonl'}));a.href=url;a.download='adc03-seq-'+result.event.seq+'.jsonl';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
for(const [seq,label] of NativeDetail.anchors){const o=document.createElement('option');o.value=String(seq);o.textContent=label+' · '+seq;$('nativeAnchor').append(o);}
clearAll();
})();
