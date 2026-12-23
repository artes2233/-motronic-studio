const {execFileSync:E,spawnSync:S}=require('child_process'),fs=require('fs'),{stripTypeScriptTypes:T}=require('node:module'),path=require('path'),assert=require('assert/strict'),{createHash}=require('crypto');
const [repo,worker,assets,sec='180']=process.argv.slice(2), h=b=>createHash('sha256').update(b).digest('hex');
const src=E('git',['-C',repo,'show','79140ad4:studio/v2/editor/src/plant.ts'],{encoding:'utf8'}); assert.equal(h(src),'66ebbe9710d690eea23abf8722495f4b4bb878907f923da6e78cd209ae3854a8');
const read=n=>fs.readFileSync(path.join(assets,n));
const pins={'7951.bin':'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822','mask.bin':'5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8','stand_zero.boot.csv':'416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83','normal_dme31.json':'fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60'};
const check=()=>{for(const [n,x] of Object.entries(pins))assert.equal(h(read(n)),x,n);assert.equal(h(fs.readFileSync(worker)),'b474a414c15ee50240d0a39c94662729aef60cb0ae246e58e87626ecd7f9ca43');}; check();
const ntc=JSON.parse(read('normal_dme31.json')).ntc, even=v=>{const n=Math.floor(v);return v===n+.5?(n%2===0?n:n+1):Math.round(v);};
const volts=(v,s,o=0)=>Math.max(0,Math.min(1023,even((v-o)/s))),nt=v=>ntc.reduce((k,x,i)=>Math.abs(even(v)-x)<Math.abs(even(v)-ntc[k])?i:k,0);
(async()=>{const {warmPlant}=await import('data:text/javascript;base64,'+Buffer.from(T(src)).toString('base64'));const out=[];
for(const [air,init,n] of [[-20,-20,+sec*25],[0,0,Math.min(+sec,40)*25],[20,82,Math.min(+sec,40)*25]]){
 const plant=warmPlant(), rows=[];for(let i=0;i<n;i++){const p=plant(0,0,air,false,i===0?{coolant:init}:{}),x=p.model,a=[volts(x.mafV,.003175,1.899),volts(x.tpsV,.005),volts(x.battery,.017025),volts(x.o2,.00125),nt(air),nt(p.ect)];assert.equal(a[1],100);rows.push([p,Math.round(p.rpm*1000),a]);}
 const input=rows.map(([,r,a])=>'1 '+[r,...a].join(' ')).join('\n')+'\n0 0 0 0 0 0 0 0\n';
 const x=S(worker,['stand_zero.boot.csv'],{cwd:assets,input,maxBuffer:64*1024**2,timeout:120000});if(x.error)throw x.error;
 assert.equal(x.status,0,x.stderr.toString());assert.equal(x.stderr.length,0);
 const L=x.stdout.toString().trim().split('\n'), W=L.filter(l=>l.startsWith('S ')).map(l=>l.split(' ').slice(1).map(Number));assert.equal(W.length,n);
 W.forEach((q,i)=>{assert.equal(q.length,14);assert.equal(q[0],i);assert.equal(q[4],rows[i][1]);assert(q[2]>=(i+1)*480000&&q[2]<=(i+1)*480000+64);if(i)assert.equal(q[1],W[i-1][2]);});assert.equal(L.at(-1),'OFF '+n+' '+W.at(-1)[2]);
 out.push({air,init,n,status:x.status,terminal:L.at(-1),tape_sha256:h(input),stdout_sha256:h(x.stdout),samples:[1,2,8,15,40,60,120,180].filter(t=>t*25<=n).map(t=>{const i=t*25-1,[p,,a]=rows[i],q=W[i];return {t,rpm_model:p.rpm,ect_model:p.ect,adc:a,cd:q[6],ae:q[9],W44D8:q[10]+256*q[11],native_tick:q[2]};})});
}check();console.log(JSON.stringify(out,null,2));})().catch(e=>{console.error(e);process.exitCode=1;});
