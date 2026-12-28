// Starts the program without its window, with an empty folder of projects, never the user's own, and with no serial port to open unless the test names one. HEADLESS: a ready-made exe (the 32-bit build for Windows 7).
const {spawn}=require('child_process'),path=require('path'),fs=require('fs'),os=require('os'),exe=process.env.HEADLESS
module.exports=(env={})=>spawn(exe||'dotnet',exe?[]:[path.join(__dirname,'../Headless/bin/Release/net8.0/MotronicApp.Headless.dll')],{env:{...process.env,MOTRONIC_PORTS:'none',MOTRONIC_PROJECTS:fs.mkdtempSync(path.join(os.tmpdir(),'mstudio-')),...env}})
// The window is a desk with panels. The older tests press controls of any panel: [data-page=x] is not a button any more, it brings the panel into sight, as Ctrl+K does.
// A control of the panel "Подключение" is pressed there and the desk comes back. tests/home.cjs and tests/layout.cjs walk through the desks by hand.
// Only the tests with a window need playwright; the ones without (car_corr, car_tune40) run where it is not installed
const web=(()=>{try{return require(process.env.PLAYWRIGHT||'playwright').chromium}catch{return{guided:true}}})()
if(!web.guided){web.guided=true;const launch=web.launch.bind(web);web.launch=async o=>{const b=await launch(o),make=b.newPage.bind(b);b.newPage=async x=>{
  const p=await make(x);await p.addInitScript(()=>{try{for(const[k,v]of[['first','tune'],['level','master']])if(!localStorage.getItem(k))localStorage.setItem(k,v)}catch{}})
  const led=f=>async(s,...a)=>{
    const to=/^\[data-page=(\w+)\]$/.exec(s)?.[1];if(to){await p.evaluate(x=>{if(typeof dock==='undefined')return;x==='tune'?(dock.use('maps'),page='tune'):go(x)},to);return}
    const back=await p.evaluate(s=>{const e=document.querySelector(s);if(!e||typeof dock==='undefined')return null;const h=document.getElementById('home');if(!h.contains(e)||seen('home'))return null;const was=[dock.desk(),page];go('home');return was},s).catch(()=>null)
    const r=await f(s,...a);if(back)await p.evaluate(([d,q])=>{if(seen('home')){dock.use(d);page=q}},back);return r}
  p.click=led(p.click.bind(p));p.selectOption=led(p.selectOption.bind(p));return p};return b}}
