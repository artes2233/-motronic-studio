"""Source-only composition of the third allowlisted recipe in the existing panel."""
from pathlib import Path
from build_f0fc_archive_card import one
ROOT=Path(__file__).resolve().parent

def wire(archive_html,checked_contract):
    # Caller must first verify the exact new production adapter/qualification.
    h=archive_html.decode("utf-8")
    h=one(h,'<option value="F0FC">F0FC / F13A · архив M10, только чтение</option>',
            '<option value="F0FC">F0FC / F13A · закреплённый опыт чтения</option>')
    h=one(h,"F0FC:Object.freeze({id:'F0FC',tag:'ARCHIVED_M10_NATIVE_READ_ONLY'",
      "F0FC:Object.freeze({id:'F0FC',tag:'B25_7951_F0FC_F13A_CALL132_READ_VIEW_VM_ONLY'")
    x="""    F0FC:Object.freeze({key:'F0FC',name:'F0FC / F13A',contract:null,
      scope:'M10: архивный нативный путь B25, только чтение. F13A [2,6] у F0FC при CD33 / D2=97, вызов 132. Новый B и возврат ещё не квалифицированы.'}),"""
    h=one(h,x,"""    F0FC:Object.freeze({key:'F0FC',name:'F0FC / F13A',contract:F13ALessonContract,
      scope:'F0FC / F13A [2,6] · слот F904 · PC 9A52 / 8228 · только call132 CD33/D2=97. Два чтения получают RAW130 вместо 129 в частном представлении; байты ROM не меняются.',
      returned:'Представление снято после двух чтений, до 9A55. Следующий call133 при D2=12 читает F134, не F13A; это другая рабочая точка, не откат.',
      labels:{cell:'Два чтения F13A (call132)',q8:'R48 Q8.8',product:'Произведение 9A55 RAW',
              published44d4:'Два байта 44D4/44D5 RAW',markers:'Установка / снятие представления'}}),""")
    h=one(h,"(driver.key==='F8CA'?'карту #99 F8C4':'F20A')","(driver.key==='F0FC'?'карту #27 F0FC':driver.key==='F8CA'?'карту #99 F8C4':'F20A')")
    x=": 'Фиксированный вход M8, один вызов под представлением, RAW и модельные такты.';"
    h=one(h,x,""":d.key==='F8CA'?'Фиксированный вход M8, один вызов под представлением, RAW и модельные такты.'
        :'Фиксированный вход M11. 44D4 RAW 40549 → 40752; при call133 обе публикации 37867. Это не откат.';""")
    x="    if(a.driver.key==='F8CA'&&Array.isArray(p.native_byte_sources)){"
    h=one(h,x,"    if(a.driver.key!=='F20A'&&Array.isArray(p.native_byte_sources)){")
    x="    return out;\n  }\n  function selectPoint(l,i){"
    h=one(h,x,"""    if(a.driver.key==='F0FC'&&p.multi_byte_atomicity==='NOT_CLAIMED')
      out.push('Исходные байты связаны по порядку наблюдений; атомарность не утверждается.');
    if(a.driver.key==='F0FC'&&p.call_id===133)
      out.push('Следующий штатный вызов: CD33 / D2=12. Нативное чтение F134, не повторное чтение F13A.');
    if(a.driver.key==='F0FC'&&p.view_read_source){
      const v=p.view_read_source;
      out.push('Нативное представление: '+v.source_member+' : строка '+v.source_line,
               'SHA-256 '+v.source_sha256, JSON.stringify(v.native_row));
    }
    return out;
  }
  function selectPoint(l,i){""")
    x="(() => {\n  const $=id=>document.getElementById(id);\n  const text=(id,x)=>{$(id).textContent=x;};\n  const token=document.querySelector('meta[name=\"m405-local-token\"]')?.content;"
    return one(h,x,(ROOT/"f13a_graph_source.js").read_text(encoding="utf-8")+"\n"+checked_contract+"\n"+x).encode("utf-8")
