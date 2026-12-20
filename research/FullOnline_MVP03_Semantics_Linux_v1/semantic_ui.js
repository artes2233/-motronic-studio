'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const txt = (id, s) => { $(id).textContent = s; };
  const data = M405.parse($('fullOnlineSemanticData').textContent);
  const P = NativeDetail.P;
  const LEVEL = Object.freeze({
    ARCHIVED_NATIVE: 'NATIVE · исходная VM-трасса',
    ARCHIVED_ISOLATED: 'ISOLATED · изолированная VM',
    STATIC_AND_ISOLATED_SUMMARY: 'STATIC + ISOLATED SUMMARY · код и сводка',
    STOCK_STATIC_ONLY: 'STATIC · исходный ROM'
  });
  const pinned = data.schema === 'motronic405.fullonline_semantic_view.v1' &&
    data.profile_id === 'b25' && data.rom_sha256 === P.rom && data.mask_sha256 === P.mask &&
    data.semantic_delta_sha256 === '08664b427b149193f8d59be4039662b78ef3d90428455120905b4d996978a8a4' &&
    data.witnesses_sha256 === '2b3a2e2ab062bc3fb5243a1d8f18465e5f86f2908a6356ae71dc150e18b8ce3d' &&
    data.maps.length === 99 && data.maps.filter(m => m.meaning_status === 'UNKNOWN').length === 83 &&
    data.proof.archive_sha256 === 'ce5ac50cb1bfc79bf68eb359c629135ad0fcd5babd9a65390e1da3d38c69328e';
  const maps = new Map(pinned ? data.maps.map(m => [m.map_id,m]) : []);
  let entry = null;

  const option = (node,value,label) => {
    const a=document.createElement('option');
    a.value=value; a.textContent=label; node.append(a);
  };
  function clear() {
    entry=null;
    $('rawSemantic').hidden=true; $('rawUseEvidence').hidden=true; $('rawUseEvidence').open=false;
    $('rawUseSite').replaceChildren(); $('rawUseSite').disabled=true;
    $('rawF20AProof').hidden=true; $('rawF20AProof').open=false;
    $('rawProofPhase').disabled=true;
    for(const id of ['rawSemanticStatus','rawSemanticNotes','rawUseDetail','rawUseSources',
                     'rawProofContext','rawProofDetail','rawProofSources'])txt(id,'');
  }
  function evidenceText(row) {
    return [
      row.archive+' · SHA-256 ZIP '+row.archive_sha256,
      row.member+' : строка '+row.line+' · SHA-256 члена '+row.member_sha256,
      'SHA-256 строки '+row.line_sha256,
      row.header || null,row.raw_line
    ].filter(x=>x!==null).join('\n');
  }
  function showUse() {
    txt('rawUseDetail',''); txt('rawUseSources',''); $('rawUseEvidence').hidden=true;
    const u=entry?.uses.find(x=>x.id===$('rawUseSite').value);
    if(!u || !LEVEL[u.evidence_level])return;
    txt('rawUseDetail',[
      'Качество: '+LEVEL[u.evidence_level],
      'Caller '+u.caller_pc+' → lookup '+u.lookup_pc+' → mask 363D → результат на PC '+u.sink_pc,
      'Дескриптор '+u.descriptor_cpu+' = '+u.descriptor_word+' · слот '+entry.slot_cpu+' · тело '+entry.body_cpu,
      'Входы: '+u.axes.map(x=>x.reg+' RAW8').join(' × ')+' · физические единицы UNKNOWN',
      'Выход: '+u.sink,
      'Формула: '+u.formula,
      'Условие: '+u.condition,
    ].join('\n'));
    const ops=u.opcodes.map(o=>'PC '+o.pc+'  '+o.bytes_hex+'  · исходный ROM SHA-256 '+o.source_sha256);
    const rows=u.witnesses.map(k=>evidenceText(data.sources[k]));
    txt('rawUseSources', rows.concat([ops.join('\n')]).join('\n\n'));
    $('rawUseEvidence').hidden=false;
  }
  function showProof() {
    txt('rawProofDetail',''); txt('rawProofSources','');
    if(entry?.header_cpu!=='F20A')return;
    const phase=$('rawProofPhase').value;
    if(!Object.hasOwn(data.proof.phases,phase))return;
    const p=data.proof.phases[phase];
    const tail=p.fallback_44cc === null
      ? 'Показан совпавший вызов после возврата байта. Состояние RAM целиком не откатывалось.'
      : '44CC на C356 и последующем E0B6: RAW '+p.fallback_44cc+' · R8C на E0C1: RAW '+p.r8c;
    const tx=p.transaction
      ? 'Частный ROM VM: '+p.transaction.before+' → '+p.transaction.after+' · PC '+p.transaction.pc+
        ' · такт '+p.transaction.tick+' · отличающихся байтов '+p.transaction.rom_delta_bytes
      : 'Исходный байт, транзакции нет.';
    txt('rawProofDetail',[
      p.label,
      'Вызов '+p.call_id+' · CD '+p.cd+' / CB '+p.cb+' · F22C: RAW '+p.cell_raw,
      tx,
      'PC C319: R48 '+p.q8_8+' Q8.8 RAW · 4663 '+p.raw4663+' RAW · такт '+p.c319_tick,
      tail
    ].join('\n'));
    txt('rawProofSources',[
      'Отдельная квитанция исходного запуска: '+data.proof.launch_receipts_sha256,
      'Отчёт этого архивного опыта: '+data.proof.witness_report_sha256,
      ...p.witnesses.map(evidenceText)
    ].join('\n\n'));
  }
  $('rawUseSite').onchange=showUse;
  $('rawProofPhase').onchange=showProof;
  document.addEventListener('m405-semantic-map',e=>{
    clear();
    const sel=e.detail;
    if(!pinned || !sel || sel.rom_sha256!==P.rom || sel.mask_sha256!==P.mask)return;
    const m=maps.get(sel.map_id);
    if(!m || m.header_cpu!==sel.header_cpu || m.body_cpu!==sel.body_cpu || m.slot_cpu!==sel.slot_cpu)return;
    entry=m;
    $('rawSemantic').hidden=false;
    txt('rawSemanticStatus', m.meaning_status==='UNKNOWN'
      ? 'UNKNOWN · назначение не доказано. Только исходная структура, физические единицы UNKNOWN.'
      : (m.raw_label_ru+' · только цифровой контекст. Физические единицы UNKNOWN.'));
    txt('rawSemanticNotes', m.notes.join('\n'));
    for(const u of m.uses){
      if(!LEVEL[u.evidence_level])continue;
      option($('rawUseSite'),u.id,u.caller_pc+' / '+u.descriptor_cpu+' → '+u.sink_pc+' · '+LEVEL[u.evidence_level]);
    }
    $('rawUseSite').disabled=!m.uses.length;
    $('rawUseSite').value=m.uses[0]?.id||'';
    showUse();
    if(m.header_cpu==='F20A' && data.proof.map_id===m.map_id && data.proof.mode==='ARCHIVED_VIRTUAL_EVIDENCE_ONLY'){
      $('rawF20AProof').hidden=false;
      $('rawProofPhase').disabled=false; $('rawProofPhase').value='A';
      txt('rawProofContext','Единственная ячейка CPU F22C, смещение BIN 0x722C, [2,3] с нуля: '+
        'узел CD45 / CB32. Вход опыта CD45 / CB35. 3542 одинаковых входных событий. Физические единицы UNKNOWN.');
      showProof();
    }
  });
  clear();
})();
