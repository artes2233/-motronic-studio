// Starts the program without its window, with an empty folder of projects, never the user's own, and with no serial port to open unless the test names one. HEADLESS: a ready-made exe (the 32-bit build for Windows 7).
const {spawn}=require('child_process'),path=require('path'),fs=require('fs'),os=require('os'),exe=process.env.HEADLESS
module.exports=(env={})=>spawn(exe||'dotnet',exe?[]:[path.join(__dirname,'../Headless/bin/Release/net8.0/MotronicApp.Headless.dll')],{env:{...process.env,MOTRONIC_PORTS:'none',MOTRONIC_PROJECTS:fs.mkdtempSync(path.join(os.tmpdir(),'mstudio-')),...env}})
// The window opens on "Подключение" and shows one section at a time. The older tests press controls of any page: for those the browser goes to the page first, as the user would,
// and comes back. tests/home.cjs walks through the sections by hand.
const web=require(process.env.PLAYWRIGHT||'playwright').chromium
if(!web.guided){web.guided=true;const launch=web.launch.bind(web);web.launch=async o=>{const b=await launch(o),make=b.newPage.bind(b);b.newPage=async x=>{
  const p=await make(x);await p.addInitScript(()=>{try{for(const[k,v]of[['first','tune'],['level','master']])if(!localStorage.getItem(k))localStorage.setItem(k,v)}catch{}})
  const led=f=>async(s,...a)=>{
    const back=await p.evaluate(s=>{const e=document.querySelector(s);if(!e||typeof go!=='function')return null;if(e.dataset.page&&e.closest('#subs')&&e.offsetParent===null){go(e.dataset.page);return'done'}const h=document.getElementById('home');if(!h.contains(e)||!h.hidden)return null;const was=page;go('home');return was},s).catch(()=>null)
    if(back==='done')return;const r=await f(s,...a);if(back)await p.evaluate(b=>{if(page==='home')go(b)},back);return r}
  p.click=led(p.click.bind(p));p.selectOption=led(p.selectOption.bind(p));return p};return b}}
