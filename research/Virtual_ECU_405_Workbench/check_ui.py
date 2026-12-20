from playwright.sync_api import sync_playwright
import studio as s,threading,csv,json
server=s.HTTPServer(('127.0.0.1',0),s.Page)
s.url='http://127.0.0.1:'+str(server.server_port)
threading.Thread(target=server.serve_forever,daemon=True).start()
with sync_playwright() as p:
 b=p.chromium.launch(headless=True)
 page=b.new_page();print('Linux Chromium headless',b.version)
 page.on('pageerror',lambda e:print(e))
 page.goto(s.url+'/'+s.token)
 for speed,raw in [(125,300),(100,852)]:
  page.locator('#s').fill(str(speed));page.locator('#r').fill(str(raw));page.click('#go')
  page.wait_for_selector('#results:visible',timeout=5000)
  assert page.locator('tbody tr').count()==12
  print(page.locator('output').inner_text())
  for fmt in ('csv','json'):
   with page.expect_download() as dl:page.click('#'+fmt)
   if fmt=='csv':rows=list(csv.reader(dl.value.path().open(),delimiter=';'))[1:]
   else:data=json.loads(dl.value.path().read_text())
  assert rows==[list(map(str,x+[speed,raw])) for x in data['rows']]
  assert data['rows'][3][5]==raw
 page.goto((s.ROOT/'Motronic_405_VM_Demo.html').as_uri())
 assert page.locator('tbody tr').count()==12 and page.locator('#go').is_hidden()
 print('2 sessions CSV/JSON and offline viewer PASS')
 b.close()
server.shutdown()
