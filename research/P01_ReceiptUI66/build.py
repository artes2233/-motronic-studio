from pathlib import Path
from zipfile import ZipFile
import hashlib,sys,json
ROOT=Path(__file__).parent
PINS={'scenario':'10b0eb1e6cde86ce61bca237fd8e26301cbdc90a3cec8e9836072940e065f3b2','receipt':'7fe539cf05e52f9e5b2a6962eb48de2510aa94ec704ea7f1771c0cb71fa01c14'}
def sha(b): return hashlib.sha256(b).hexdigest()
def replace(s,a,b):
 assert s.count(a)==1,a
 return s.replace(a,b)
def build(scenario,receipt,out):
 for p,k in [(scenario,'scenario'),(receipt,'receipt')]: assert sha(p.read_bytes())==PINS[k]
 with ZipFile(scenario) as a, ZipFile(receipt) as b:
  assert a.testzip() is None and b.testzip() is None
  core=a.read('WinScenario64/core.js'); assert core==b.read('accepted_core.js')
  ui=a.read('WinScenario64/ui.js').decode(); head=a.read('WinScenario64/head.html').decode(); rec=b.read('receipt.js').decode()
  head += '''<section><h2>3. Квитанция сценария и журнала</h2><p>Выберите именно сохранённый bench-v1.json, отправленный исполнителю. Это отдельный файл, не текущие значения редактора. Проверяется содержимое пары, не личность исполнителя и не свежесть опыта.</p><label>Сохранённый сценарий <input type="file" id="receiptFile" accept=".json"></label><button id="checkReceipt" disabled>Сверить с открытым журналом</button><button id="exportReceipt" disabled>Скачать квитанцию JSON</button><p id="pairStatus" role="status"></p><pre id="pairResult"></pre></section>'''
  insert='''let pairGeneration=0,pairReceipt=null;
function invalidatePair(){pairGeneration++;pairReceipt=null;$('exportReceipt').disabled=true;$('pairResult').textContent='';$('pairStatus').textContent='Квитанция не проверена';$('checkReceipt').disabled=!(log&&$('receiptFile').files[0]);}
$('receiptFile').onchange=invalidatePair;
$('checkReceipt').onclick=async()=>{invalidatePair();if(!log||!$('receiptFile').files[0])return;const token=pairGeneration,current=log,file=$('receiptFile').files[0];$('checkReceipt').disabled=true;status('pairStatus','Проверка пары…');try{const result=await Receipt65.accept(await read(file,65536),current.original);if(token!==pairGeneration||current!==log||file!==$('receiptFile').files[0])return;pairReceipt=result;status('pairStatus','Содержимое совпало. Идентичность исполнения UNKNOWN; не цифровая подпись.');status('pairResult',JSON.stringify(result,null,2));$('exportReceipt').disabled=false;}catch(e){if(token===pairGeneration){status('pairStatus','Отклонено: '+e.message);}}finally{if(token===pairGeneration)$('checkReceipt').disabled=!(log&&$('receiptFile').files[0]);}};
$('exportReceipt').onclick=()=>{if(pairReceipt)save('scenario-receipt.json',JSON.stringify(pairReceipt,null,2)+'\\n','application/json');};
'''
  ui=replace(ui,"const actions=['exportLog'",insert+"const actions=['exportLog'")
  ui=replace(ui,'function clear(){log=null;','function clear(){log=null;invalidatePair();')
  ui=replace(ui,'log=next;const m=','log=next;invalidatePair();const m=')
  out.mkdir(parents=True,exist_ok=True)
  for n,d in [('core.js',core),('accepted_core.js',core),('receipt.js',rec.encode()),('ui.js',ui.encode()),('head.html',head.encode()),('START_RU.html',(head+'\n<script>\n'+core.decode()+'\n</script>\n<script>\n'+rec+'\n</script>\n<script>\n'+ui+'\n</script>\n').encode())]: (out/n).write_bytes(d)
  (out/'INPUTS.json').write_text(json.dumps(PINS,indent=2)+'\n')
if __name__=='__main__': build(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]))
