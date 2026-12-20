from pathlib import Path
from playwright.sync_api import sync_playwright
import json,hashlib
P=Path(__file__).parent
results=[]
def check(name,value):
 assert value,name
 results.append(name)
with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True)
 page=browser.new_page(viewport={'width':1440,'height':1000},accept_downloads=True)
 errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto((P/'Motronic_Studio_Engine_Overview.html').as_uri(),wait_until='load',timeout=15000)
 check('two charts rendered',page.locator('#ed-rpmgraph path').count()>5 and page.locator('#ed-secondgraph path').count()>5)
 check('initial row',page.locator('#ed-count').inner_text()=='1 / 2000')
 page.locator('#ed-seek').evaluate('(e)=>{e.value=799;e.dispatchEvent(new Event("input"))}')
 check('seek 8s',page.locator('#ed-count').inner_text()=='800 / 2000' and '2' in page.locator('#ed-rpm').inner_text())
 check('source label',page.locator('#ed-filename').inner_text()=='scenario.csv')
 page.screenshot(path=str(P/'preview.png'),full_page=True)
 meta=json.loads((P/'source_manifest.json').read_text())
 with page.expect_download() as dl:page.locator('#ed-export').click()
 check('exact exported scenario',hashlib.sha256(Path(dl.value.path()).read_bytes()).hexdigest()==meta['datasets']['scenario']['sha256'])
 page.locator('#ed-source').select_option('feedback')
 check('feedback mode',page.locator('#ed-count').inner_text()=='1 / 1500' and page.locator('#ed-secondtitle').inner_text()=='Внешняя нагрузка')
 check('missing coolant not zero',page.locator('#ed-tempbig').inner_text()=='—')
 with page.expect_download() as dl:page.locator('#ed-export').click()
 check('exact exported feedback',hashlib.sha256(Path(dl.value.path()).read_bytes()).hexdigest()==meta['datasets']['feedback']['sha256'])
 with page.expect_download() as dl:page.locator('#ed-meta').click()
 d=json.loads(Path(dl.value.path()).read_text());check('source json',d['csv_sha256']==meta['datasets']['feedback']['sha256'] and d['rows']==1500)
 page.locator('#ed-play').click();page.wait_for_timeout(420);page.locator('#ed-play').click();check('play pause',page.locator('#ed-count').inner_text()!='1 / 1500')
 page.locator('#ed-reset').click();check('reset',page.locator('#ed-count').inner_text()=='1 / 1500')
 page.set_viewport_size({'width':430,'height':900});page.screenshot(path=str(P/'preview_mobile.png'),full_page=True);check('mobile no page overflow',page.evaluate('document.documentElement.scrollWidth<=innerWidth'))
 check('no JS exceptions',not errors)
 browser.close()
print(json.dumps({'status':'PASS','tests':results,'scope':'standalone read-only component only; no M19 runtime, ECU or VM'},ensure_ascii=False,indent=2))
