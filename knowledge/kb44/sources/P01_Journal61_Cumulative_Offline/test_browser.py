"""Headless Chromium integration; all network responses supplied by local fixture."""
from pathlib import Path
import json,csv,io
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parent
html=(ROOT/'generated/Motronic405_Local.html').read_text()
f=json.loads((ROOT/'generated/fixtures.json').read_text())['B25']
requests=[]; errors=[]; session_no=0; receipt_index=0
def route_handler(route):
    global session_no,receipt_index
    req=route.request
    if req.url=='http://motronic.invalid/':
        route.fulfill(status=200,content_type='text/html; charset=utf-8',body=html)
        return
    path=req.url.removeprefix('http://motronic.invalid')
    requests.append((req.method,path))
    if path=='/api/live/mux/start':
        session_no+=1;receipt_index=0
        r={'status':'paused','profile':'mux','session':'fixture-'+str(session_no),'state':f['receipts'][0]}
    elif path=='/api/live/command':
        payload=req.post_data_json
        if payload['op']=='RUN':
            receipt_index+=1
            r={'status':'paused','profile':'mux','session':'fixture-'+str(session_no),'state':f['receipts'][receipt_index]}
        elif payload['op']=='CANCEL':r={'status':'cancelled'}
        else:raise AssertionError(payload)
    else:
        route.fulfill(status=404,body='fixture: route not allowed');return
    route.fulfill(status=200,content_type='application/json',body=json.dumps(r))
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
    ctx=browser.new_context(accept_downloads=True)
    ctx.route('**/*',route_handler)
    page=ctx.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto('http://motronic.invalid/')
    page.wait_for_selector('#j61_rows tr')
    assert page.locator('#j61_rows tr').count()==32
    assert page.locator('#j61_rows').inner_text().count('same_payload')==8
    page.select_option('#j61_field','008E')
    assert page.locator('#j61_rows tr').count()==4
    assert [r[3] for r in page.locator('#j61_rows tr').evaluate_all('(rr)=>rr.map(r=>Array.from(r.cells,c=>c.textContent))')]==['4','5','5','0']
    page.fill('#j61_budget','0');page.locator('#j61_budget').dispatch_event('change')
    assert 'STALE' in page.locator('#j61_rows').inner_text()
    with page.expect_download() as d:page.click('#j61_export')
    data=list(csv.DictReader(io.StringIO(Path(d.value.path()).read_text())))
    assert len(data)==32 and sum(x['repeat']=='same_payload' for x in data)==8
    print('PASS browser archive/filter/stale/download, 32 exported rows')
    # No actual server/VM; the UI runs through its original event handlers.
    page.click('#clear')
    page.click('#mux_start')
    page.wait_for_function("document.querySelector('#j61_run').value==='local:1'")
    assert 'MISSING' in page.locator('#j61_rows').inner_text()
    page.fill('#mux_target','12000000');page.click('#mux_run')
    page.wait_for_function("document.querySelector('#j61_info').textContent.includes('12000008')")
    page.select_option('#j61_field','ADC0 sampled')
    assert page.locator('#j61_rows tr').count()==2
    assert '564' in page.locator('#j61_rows').inner_text()
    page.click('#mux_cancel');page.wait_for_function("document.querySelector('#j61_info').textContent.includes('cancelled')")
    page.click('#mux_start')
    page.wait_for_function("document.querySelector('#j61_run').value==='local:2'")
    assert page.locator('#j61_rows tr').count()==1
    assert 'MISSING' in page.locator('#j61_rows').inner_text()
    page.select_option('#j61_run','local:1')
    assert page.locator('#j61_rows tr').count()==2
    assert '12000008' in page.locator('#j61_info').inner_text()
    assert errors==[],errors
    assert requests==[('POST','/api/live/mux/start'),('POST','/api/live/command'),('POST','/api/live/command'),('POST','/api/live/mux/start')],requests
    print('PASS browser original handlers with archived fixtures, cancel/new run separate, zero page errors')
    browser.close()
