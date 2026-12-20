"""Patch only the two verified existing entrypoints, not a new GUI or server."""
from pathlib import Path
import hashlib
import sys
HERE=Path(__file__).resolve().parent
PAGE_SHA="dff4a445492ec1b4c25c3b011d71c49962fc1086d6bc11341d9e80ea3508279f"
SERVE_SHA="b72c66dd34e6cbefbcd1e4643bfed5b50d6b56c3c702b47b41235b67042aae8c"

def verified(p,want):
    b=p.read_bytes()
    if hashlib.sha256(b).hexdigest()!=want:raise ValueError("upstream SHA "+p.name)
    return b.decode("utf-8")

def once(s,before,after):
    if s.count(before)!=1:raise ValueError("upstream anchor "+repr(before))
    return s.replace(before,after,1)

def page_from(p):
    s=verified(p,PAGE_SHA)
    s=once(s,"connect-src 'none'","connect-src 'self'")
    s=once(s,"<title>","<meta name=\"m405-local-token\" content=\"NAME_LOCAL_TOKEN_VALUE\"><title>")
    s=once(s,"ОФЛАЙН · HTML не исполняет прошивку. Только подготовка входов и просмотр импортированных результатов. Нет доступа к ЭБУ, сети или транспортным интерфейсам.",
             "ОФЛАЙН · Оригинальная прошивка запускается отдельным локальным процессом Linux. HTML сам VM не исполняет. Нет доступа к ЭБУ или физическому транспорту.")
    s=once(s,"<p id=\"scenarioStatus\" role=\"status\"></p>",
      '<p id="scenarioStatus" role="status"></p><button id="freshExample" hidden>Подставить пример ADC0</button><button id="freshRun" hidden>Запустить виртуальный B25</button><p id="freshRunStatus" role="status"></p>')
    s=once(s,"Отдельный будущий Windows VM должен принять сценарий и создать результат.",
           "Локальный Linux-режим принимает 2–12 млн модельных тактов.")
    s=once(s,'<label>Журнал native_full_export.jsonl.gz', (HERE/"fresh_section.html").read_text()+"\n<label>Архив native_full_export.jsonl.gz")
    s=once(s,"$('exportScenario').onclick=", "globalThis.MotronicFreshConfig=(config)=>config?setConfig(config):getConfig();\n$('exportScenario').onclick=")
    s=once(s,".join('\\n');}\nfunction number(s)",".join('\\n');document.dispatchEvent(new Event('m405-scenario-configured'));}\nfunction number(s)")
    s=once(s,"let archive=null,result=null,loadId=0,queryId=0,sourceId=0;",
       "let archive=null,result=null,loadId=0,queryId=0,sourceId=0;\nconst isFresh=(a)=>a?.mode==='FRESH_STOCK_B25_VM';")
    s=once(s,"'Архив прогона: '+r.source_archive_sha256,'Архив наблюдателя: '+r.observer_archive_sha256,",
       "'Привязка: '+(r.source_manifest_sha256??'UNKNOWN'),'Источник прогона: '+(r.source_mode??'ARCHIVE'),")
    s=once(s,"'Сценарий: UNKNOWN (SHA не предоставлен)'","'Сценарий: '+(r.scenario_sha256??'UNKNOWN (SHA не предоставлен)')")
    s=once(s,"архивная запись; причина / возраст последнего изменения UNKNOWN","модельная запись; причина / возраст последнего изменения UNKNOWN")
    s=once(s,"s('nativeStatus','Закреплённый архив SHA проверен. Показано точное событие, не новый запуск VM.');",
       "s('nativeStatus',isFresh(a)?'Точное исходное событие нового модельного прогона.':'Закреплённый архив SHA проверен. Показано точное событие, не новый запуск VM.');")
    s=once(s,"$('nativeExport').disabled=false;$('nativeSource').disabled=false;$('nativePrev').disabled=seq===1;$('nativeNext').disabled=seq===NativeDetail.P.events;",
       "$('nativeExport').disabled=false;$('nativeSource').disabled=isFresh(a);$('nativePrev').disabled=seq===1;$('nativeNext').disabled=seq===(a.events??NativeDetail.P.events);")
    s=once(s,"s('nativeSourceStatus','Для сверки строки выберите '+r.source_member.split('/').at(-1)+' из исходного архива.');",
       "s('nativeSourceStatus',isFresh(a)?'Источник и полная строка проверены локальным сервером. Исходный CSV в полном ZIP.':'Для сверки строки выберите '+r.source_member.split('/').at(-1)+' из исходного архива.');")
    s=once(s,"$('nativeFile').onchange=async()=>{const token=++loadId;clearAll();",
       "$('nativeFile').onchange=async()=>{window.dispatchEvent(new Event('m405-archive-selected'));const token=++loadId;clearAll();$('nativeSeq').max=String(NativeDetail.P.events);")
    s=once(s,"for(const [seq,label] of NativeDetail.anchors)",'''globalThis.MotronicNativeFresh=Object.freeze({
 use(a){loadId++;clearAll();archive=a;$('nativeSeq').max=String(a.events);$('nativeSeq').value='1';$('nativeGo').disabled=false;
        s('nativeStatus','Новый прогон. Выберите точный seq на графике или в поле.');},
 clear(){if(isFresh(archive)){clearAll();s('nativeStatus','Активный новый прогон снят.');}},
 at(seq){if(isFresh(archive)){ $('nativeSeq').value=String(seq);return go();}}
});
for(const [seq,label] of NativeDetail.anchors)''')
    return once(s,"</html>","<script>\n"+(HERE/"fresh_ui.js").read_text()+"\n</script>\n</html>")

def serve_from(p):
    s=verified(p,SERVE_SHA)
    s=once(s,"import argparse\n","import argparse\nimport fresh_bridge\n")
    routes="('/api/mvp03/run','/api/mvp03/window','/api/mvp03/event','/api/mvp03/export')"
    s=once(s,"def limits():","FRESH_ROUTES="+routes+"\n\ndef limits():")
    s=once(s,"('/api/run','/api/live/start','/api/live/mux/start','/api/live/command'):",
      "('/api/run','/api/live/start','/api/live/mux/start','/api/live/command')+FRESH_ROUTES:")
    s=once(s,"if self.path!='/api/live/command':config=renderer['validate'](config)",
      "if self.path not in FRESH_ROUTES and self.path!='/api/live/command':config=renderer['validate'](config)")
    s=once(s,"except (ValueError,UnicodeError,TimeoutError,RecursionError):\n            self.fail(400",
        "except (ValueError,UnicodeError,TimeoutError,RecursionError):\n            if self.path=='/api/mvp03/run':self.server.fresh.close()\n            self.fail(400")
    s=once(s,"        try:\n            if self.path=='/api/live/start':",
'''        if self.path in FRESH_ROUTES:
            try:
                out=self.server.fresh.request(self.path.rsplit('/',1)[-1],config)
                if isinstance(out,bytes):
                    self.send_data(200,out,'application/zip')
                else:
                    self.json(200,out)
            except subprocess.TimeoutExpired:self.fail(504,'Локальная VM не уложилась в лимит времени.')
            except ValueError as exc:self.fail(409,str(exc))
            except (OSError,RuntimeError,OverflowError):self.fail(503,'Новый прогон или экспорт не подтверждён.')
            return
        try:
            if self.path=='/api/live/start':''')
    s=once(s,"s.page=(ROOT/'Motronic405_Local.html').read_text(encoding='utf-8')","s.page=(ROOT/'Fresh_NativeDetail68.html').read_text(encoding='utf-8')\n                s.fresh=fresh_bridge.FreshBridge(Path(td),ROOT/'observer',a.rom,a.mask)")
    return once(s,"finally:s.live.close()","finally:\n                    s.fresh.close()\n                    s.live.close()")

def main():
    work=Path(sys.argv[1])
    p=Path(sys.argv[2])
    for filename,s in (("Fresh_NativeDetail68.html",page_from(p)),("serve_fresh.py",serve_from(work/"serve.py"))):
        with (work/filename).open("x",encoding="utf-8",newline="\n") as f:f.write(s)
if __name__=="__main__":main()

