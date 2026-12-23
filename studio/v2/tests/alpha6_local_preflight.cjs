'use strict';
// Offline/read-only. Never connects to localhost, opens a browser or starts Studio/VM.
// Disk bytes can disprove compatibility; they cannot prove a guest run.
const fs=require('node:fs'), path=require('node:path'), crypto=require('node:crypto');
const SOURCE='599a8c39800f31cb4301da74217928db56db5ba0';
const profile=Object.freeze({
 '7951.bin':[32768,'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'],
 'mask.bin':[8192,'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'],
 'stand_zero.boot.csv':[142,'416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83'],
 'normal_dme31.json':[11868,'fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60']
});
const sources=Object.freeze({
 'host/MapMonitor.cs':'c4921c5bdb74700f3fe6c7f657d3dad4a252718b',
 'host/ApproxM50.cs':'a4f1b250749a8af0c059aa6217f84d68596b9333',
 'host/Studio.cs':'6251034d8280133847d87000fd08d9589371b5b4',
 'editor/src/DeskControls.tsx':'874464f3fa6845d9e0938bfedf1a88f3edecd803'
});
const sha=(s)=>crypto.createHash('sha256').update(s).digest('hex');
function read(file,lim){try{const st=fs.lstatSync(file);if(!st.isFile()||st.size<=0||st.size>lim)return {status:'INVALID_FILE'};return {status:'READ',buf:fs.readFileSync(file)};}catch(e){return {status:e.code==='ENOENT'?'MISSING':'UNREADABLE'};}}
function match(file,pin,lim,exactSize){const v=read(file,lim);if(!v.buf)return v.status;if(exactSize&&v.buf.length!==exactSize)return 'SIZE_MISMATCH';if(typeof pin!=='string'||!/^[a-f0-9]{64}$/.test(pin))return 'NO_INDEPENDENT_PIN';return sha(v.buf)===pin?'MATCH':'SHA_MISMATCH';}
function coldGate(blobs){
 const files={};
 for(const [name,pin] of Object.entries(sources)){
   if(typeof blobs[name]!=='string')return {status:'UNKNOWN_SOURCE',needed:name};
   const bytes=Buffer.from(blobs[name].replace(/\r\n/g,'\n'));
   const digest=crypto.createHash('sha1').update('blob '+bytes.length+'\0').update(bytes).digest('hex');
   if(digest!==pin)return {status:'REVIEW_SOURCE_CHANGED',changed:name};
   files[name]=bytes.toString();
 }
 const supportedEvidence=files['host/MapMonitor.cs'].includes('l<=60&&a>=0&&a<=50')&&files['host/MapMonitor.cs'].includes('int Pedal,Load=11,Intake=20,Hold;')&&files['host/ApproxM50.cs'].includes('Rpm=900;Ect=82;')&&files['host/Studio.cs'].includes('monitor.SetInputs(v[0],v[1],v[2],v.Length==4?v[3]:0);')&&files['editor/src/DeskControls.tsx'].includes('min={0} max={50} value={staged[2]} disabled={!running}');
 return supportedEvidence?{status:'NOT_AVAILABLE',scope:'pinned Alpha 6 source, before crank; not a native run',requestedC:{ect:-20,iat:-20},initialModelC:{ect:82,iat:20},acceptedIntakeRangeC:[0,50],canSetPreCrankBoth:false}:{status:'REVIEW_EVIDENCE'};
}
function report({install,source,manifest,edge,platform=process.platform}){
 const p=Object.fromEntries(Object.entries(profile).map(([n,[size,pin]])=>[n,match(path.join(install,'runtime-win',n),pin,size,size)]));
 // Out-of-band BUILD receipt, not a candidate's self-asserted SHA256SUMS.txt.
 const verified=manifest&&manifest.source===SOURCE&&manifest.kind==='native-production'&&manifest.actuatorReceipts===true&&manifest.b25Compatible===true&&manifest.synthetic===false&&manifest.pipeTest===false&&manifest.clockHz===12000000&&['host','worker','html'].every(k=>typeof manifest[k]==='string'&&/^[a-f0-9]{64}$/.test(manifest[k]));
 const pin=(k)=>verified?manifest[k]:null;
 const pkg={host:match(path.join(install,'MotronicStudio2.exe'),pin('host'),32e6),worker:match(path.join(install,'runtime-win','MotronicMapWorker12B25.exe'),pin('worker'),8e6),html:match(path.join(install,'Studio.html'),pin('html'),64e6)};
 const blobs={};for(const n of Object.keys(sources)){const x=read(path.join(source,n),1e6);if(x.buf)blobs[n]=x.buf.toString('utf8');}
 const blockers=[];if(platform!=='win32')blockers.push('WINDOWS_REQUIRED');if(!edge)blockers.push('MS_EDGE_CHANNEL_NOT_FOUND');if(!verified)blockers.push('INDEPENDENT_BUILD_RECEIPT_REQUIRED');if(Object.values(pkg).some(x=>x!=='MATCH'))blockers.push('PACKAGE_NOT_VERIFIED');if(Object.values(p).some(x=>x!=='MATCH'))blockers.push('PRIVATE_INPUTS_NOT_VERIFIED');
 return {schema:'motronic.alpha6.native-preflight/v1',source:SOURCE,status:blockers.length?'BLOCKED':'SELECTED_FILES_MATCHED_NOT_ACCEPTANCE',nativeSoak:'NOT_RUN',nativePair:'NOT_RUN',profile:p,pkg,cold:coldGate(blobs),blockers};
}
function findEdge(){return ['ProgramFiles','ProgramFiles(x86)','LOCALAPPDATA'].map(k=>process.env[k]).filter(Boolean).some(d=>{try{return fs.statSync(path.join(d,'Microsoft','Edge','Application','msedge.exe')).isFile();}catch{return false;}});}
if(require.main===module){
 const [install,source,receipt]=process.argv.slice(2);
 if(!install||!source){console.error('Usage: node alpha6_local_preflight.cjs <installation> <trusted-checkout/studio/v2> [independent-build-receipt.json]');process.exit(1);}
 let manifest=null;if(receipt){const v=read(receipt,16384);if(!v.buf)throw Error('Cannot read build receipt');manifest=JSON.parse(v.buf);}
 const out=report({install,source,manifest,edge:findEdge()});console.log(JSON.stringify(out,null,2));if(out.status==='BLOCKED')process.exitCode=2;
}
module.exports={report,coldGate,profile,sources,findEdge,SOURCE};
