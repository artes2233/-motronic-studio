'use strict'
const fs=require('node:fs'), assert=require('node:assert/strict'), path=require('node:path')
const {spawn}=require('node:child_process')
const {chromium}=require(process.env.PLAYWRIGHT||'playwright')
async function main(){
  const [dll,...files]=process.argv.slice(2)
  assert.equal(files.length,2)
  const dir=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'m173-ui-'))
  const server=spawn('dotnet',[dll],{windowsHide:true,env:{...process.env,MOTRONIC_PROJECTS:dir,MOTRONIC_BENCH_CACHE:path.join(dir,'bench'),MOTRONIC_PORTS:'none'}})
  let browser
  try {
    const url=await new Promise((yes,no)=>{server.stdout.once('data',d=>yes(String(d).trim()));server.once('exit',n=>no(Error('Server exit '+n)));server.stderr.on('data',d=>process.stderr.write(d))})
    browser=await chromium.launch({executablePath:process.env.CHROME_EXE})
    const page=await browser.newPage()
    await page.addInitScript(()=>{localStorage.setItem('first','tune');localStorage.setItem('level','master')})
    await page.goto(url)
    await page.waitForFunction(()=>typeof map!=='undefined' && map)
    for(const file of files){
      await page.setInputFiles('#openFile',file)
      await page.waitForFunction(name=>state.file?.source===name,path.basename(file))
      await page.evaluate(()=>dock.use('maps'))
      await page.locator('#adc173 summary').click()
      await page.locator('#rpm173').fill('200')
      await page.locator('#inputs173 input').nth(2).fill('80')
      await page.locator('#inputs173 input').nth(3).fill('180')
      await page.locator('#run173').click()
      await page.waitForSelector('#grid td.read173')
      const opts=await page.locator('#maps173 option').allTextContents()
      assert.equal(opts.length,2)
      assert.match(await page.locator('#status173').innerText(),/776/)
      for(const n of [0,1]){
        await page.selectOption('#maps173',{index:n})
        const cells=await page.locator('#grid td.read173').evaluateAll(ts=>ts.map(t=>t.title.split(' ')[0]).sort())
        assert([['0x4A27','0x4A28'],['0x4A46','0x4A47']].some(pair=>pair.join()===cells.join()))
      }
      await page.locator('#rpm173').fill('1500')
      assert.equal(await page.locator('#grid td.read173').count(),0)
      await page.locator('#adc173 summary').click()
      console.log('PASS Windows UI',await page.locator('#tag173').innerText(),'shaft, separate temperature cells, stale trace cleared')
    }
  } finally {if(browser)await browser.close();server.kill()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
