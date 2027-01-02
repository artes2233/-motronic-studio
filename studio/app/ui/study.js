'use strict'
// The study of a recording: any reading against any other as dots, or the mean in the cells of a map; the colour is a third reading or the difference of two; conditions leave out what does not belong.
;(()=>{
const VARS=()=>[...journal.channels().map(([n,u,k,d])=>({n,u,k,d})),{n:'Зонд, вольты',u:'В',k:17,d:2},{n:'Время',u:'с',k:0,d:1}],by=k=>VARS().find(v=>v.k===k)
const QUICK=[['warm','Прогретый мотор',r=>r[6]===null||r[6]>=70],['cut','Без сброса газа',r=>r[13]!==0&&!(r[5]<1.5&&r[1]>1600)],['calm','Педаль не двигается',(r,i,d)=>{for(let j=i;j>=0&&r[0]-d[j][0]<.4;j--)if(Math.abs((d[j][5]??0)-(r[5]??0))>2)return false;return true}],['wot','Полный газ',r=>r[5]>75]]
let S={mode:'dots',x:1,y:2,z:3,m:'',grid:'',on:['cut'],f:[]};try{const s=JSON.parse(store.get('study','null'));if(s&&Array.isArray(s.f)&&Array.isArray(s.on))S={...S,...s}}catch{}
const keep=()=>{store.set('study',JSON.stringify(S));key=''};let key='',pts=[],hover=null
function options(){
  const l=VARS(),fill=(id,extra,v)=>{const s=$(id);s.replaceChildren(...extra.map(([value,textContent])=>el('option',{value,textContent})),...l.map(x=>el('option',{value:x.k,textContent:x.n})));s.value=String(v)}
  fill('stX',[],S.x);fill('stY',[],S.y);fill('stZ',[['','один цвет'],['n','сколько точек']],S.z);fill('stMinus',[['','ничего']],S.m)
  const u=journal.usable();$('stGrid').replaceChildren(el('option',{value:'',textContent:'равные шаги'}),...u.map(m=>el('option',{value:m.id,textContent:m.title})));if(S.grid&&!u.some(m=>String(m.id)===String(S.grid)))S.grid='';$('stGrid').value=S.grid
  for(const b of document.querySelectorAll('[data-sv]'))b.setAttribute('aria-pressed',b.dataset.sv===S.mode);$('stGridBox').hidden=S.mode!=='cells';const map_=S.mode==='cells'&&S.grid;$('stX').disabled=$('stY').disabled=!!map_
  $('stDots').hidden=S.mode!=='dots';$('stTableBox').hidden=S.mode!=='cells'
  $('stFilters').replaceChildren(...QUICK.map(([id,t])=>{const b=el('button',{textContent:t,className:'chipBtn',onclick:()=>{S.on=S.on.includes(id)?S.on.filter(x=>x!==id):[...S.on,id];keep();options()}});b.setAttribute('aria-pressed',S.on.includes(id));return b}),
    ...S.f.map((f,i)=>{const s=el('select',{ariaLabel:'Величина условия',onchange:e=>{f.k=+e.target.value;keep()}},...l.map(x=>el('option',{value:x.k,textContent:x.n})));s.value=f.k;const n=(p,t)=>{const e=el('input',{value:f[p]??'',placeholder:t,inputMode:'decimal',ariaLabel:t,onchange:ev=>{const v=num(ev.target.value);f[p]=ev.target.value.trim()===''||!Number.isFinite(v)?null:v;keep()}});return e};return el('span',{className:'cond'},s,n('a','от'),n('b','до'),el('button',{textContent:'×',title:'Убрать условие',onclick:()=>{S.f.splice(i,1);keep();options()}}))}),
    el('button',{id:'stAdd',textContent:'+ Условие',onclick:()=>{if(S.f.length<6)S.f.push({k:1,a:null,b:null});keep();options()}}))}
for(const[id,p]of[['stX','x'],['stY','y']])$(id).onchange=e=>{S[p]=+e.target.value;keep()}
$('stZ').onchange=e=>{const v=e.target.value;S.z=v===''||v==='n'?v:+v;keep()};$('stMinus').onchange=e=>{S.m=e.target.value===''?'':+e.target.value;keep()};$('stGrid').onchange=e=>{S.grid=e.target.value;keep();options()}
for(const b of document.querySelectorAll('[data-sv]'))b.onclick=()=>{S.mode=b.dataset.sv;keep();options()}

/** The rows that pass. The mixture is measured in the exhaust, a moment after it was burnt: its row gets the speed and the load of that moment. */
function rows(){
  const d=journal.data(),q=QUICK.filter(f=>S.on.includes(f[0])),sel=journal.sel(),late=[S.x,S.y,S.z,S.m].includes(3),out=[];let j=0
  for(let i=0;i<d.length;i++){const r=d[i];if(sel&&(r[0]<sel[0]||r[0]>sel[1])||q.some(f=>!f[2](r,i,d))||S.f.some(f=>{const v=r[f.k];return typeof v!=='number'?f.a!==null||f.b!==null:f.a!==null&&v<f.a||f.b!==null&&v>f.b}))continue
    let w=r;if(late){const at=r[0]-.07-480/Math.max(600,r[1]);while(j<i&&d[j+1][0]<=at)j++;w=d[j][0]<=at?d[j]:null;if(!w||w[5]<1.5&&w[1]>1600)continue}
    out.push([r,w])}
  return{all:d.length,out,late}}
const val=(p,k)=>k===3?p[0][3]:k===''?0:p[1][k]
/** What the colour means: a reading, or one minus the other. */
const zOf=p=>{if(S.z===''||S.z==='n')return 0;const a=val(p,S.z),b=S.m===''?0:val(p,S.m);return typeof a==='number'&&typeof b==='number'?a-b:null}
const nice=(lo,hi,n)=>{const s=(hi-lo)/n||1,p=10**Math.floor(Math.log10(s)),m=[1,2,2.5,5,10].find(m=>m*p>=s)*p,o=[];for(let v=Math.ceil(lo/m)*m;v<=hi+1e-9;v+=m)o.push(+v.toFixed(6));return o}
const range=l=>{let lo=1/0,hi=-1/0;for(const v of l){if(v<lo)lo=v;if(v>hi)hi=v}return[lo,hi]}
const zName=()=>S.z===''?'':S.z==='n'?'сколько точек':by(S.z).n+(S.m===''?'':' минус '+by(S.m).n)
/** Numbers round zero get the two ends of the colours, all others run from the smallest to the largest. */
const scale=l=>{const[a,b]=range(l),both=S.m!==''&&S.z!==''&&S.z!=='n';if(both){const m=Math.max(Math.abs(a),Math.abs(b))||1;return[-m,m]}return b>a?[a,b]:[a-.5,b+.5]}
function dots(R){
  const cv=$('stDots'),w=cv.parentElement.clientWidth,h=cv.parentElement.clientHeight;if(w<80||h<80)return;const g=fit(cv,w,h),css=getComputedStyle(document.documentElement),C=n=>css.getPropertyValue(n),X=by(S.x),Y=by(S.y)
  let l=R.out.map(p=>[val(p,S.x),val(p,S.y),zOf(p),p[0]]).filter(p=>typeof p[0]==='number'&&typeof p[1]==='number'&&p[2]!==null);g.font='13px '+face();pts=[]
  if(!l.length){g.fillStyle=C('--soft');g.fillText(R.all?'Подходящих точек нет. Уберите лишние условия.':'Нет записи. Откройте её в панели «Журнал» или запустите стенд.',12,26);return l}
  const[x0,x1]=range(l.map(p=>p[0])),[y0,y1]=range(l.map(p=>p[1])),L=58,B=34,rT=S.z===''?14:78,px=(x1-x0||1)*.03,py=(y1-y0||1)*.05,fx=v=>L+(v-x0+px)/(x1-x0+2*px||1)*(w-L-rT),fy=v=>h-B-(v-y0+py)/(y1-y0+2*py||1)*(h-B-12)
  g.lineWidth=1;for(const v of nice(x0,x1,Math.max(3,Math.floor(w/110)))){g.strokeStyle=C('--line');g.beginPath();g.moveTo(fx(v),8);g.lineTo(fx(v),h-B);g.stroke();g.fillStyle=C('--soft');g.textAlign='center';g.fillText(String(v),fx(v),h-B+16)}
  for(const v of nice(y0,y1,Math.max(3,Math.floor(h/60)))){g.strokeStyle=C('--line');g.beginPath();g.moveTo(L,fy(v));g.lineTo(w-rT,fy(v));g.stroke();g.fillStyle=C('--soft');g.textAlign='right';g.fillText(String(v),L-7,fy(v)+4)}
  g.fillStyle=C('--ink');g.textAlign='right';g.fillText(`${X.n}, ${X.u}`,w-rT-2,h-4);g.textAlign='left';g.fillText(`${Y.n}, ${Y.u}`,L+6,20)
  let near=null;if(S.z==='n'){near=new Map;const c=p=>Math.floor(fx(p[0])/14)+','+Math.floor(fy(p[1])/14);for(const p of l)near.set(c(p),(near.get(c(p))||0)+1);l=l.map(p=>[p[0],p[1],near.get(c(p)),p[3]])}
  const[z0,z1]=S.z===''?[0,1]:scale(l.map(p=>p[2])),k=Math.max(1,Math.ceil(l.length/9000)),big=l.length<600?3.2:l.length<4000?2.4:1.7
  for(let i=0;i<l.length;i+=k){const p=l[i],a=fx(p[0]),b=fy(p[1]);g.fillStyle=S.z===''?C('--acc'):vivid((p[2]-z0)/(z1-z0));g.globalAlpha=.85;g.beginPath();g.arc(a,b,big,0,7);g.fill();pts.push([a,b,p])}g.globalAlpha=1
  if(S.z!==''){for(let i=0;i<60;i++){g.fillStyle=vivid(1-i/59);g.fillRect(w-rT+16,14+i*(h-B-20)/60,12,(h-B-20)/60+1)}g.fillStyle=C('--soft');g.textAlign='left';const d=S.z==='n'?0:by(S.z).d;g.fillText(z1.toFixed(d),w-rT+33,24);g.fillText(((z0+z1)/2).toFixed(d),w-rT+33,(h-B)/2+4);g.fillText(z0.toFixed(d),w-rT+33,h-B-6)}
  if(replay.on()){const q=pts.reduce((m,p)=>Math.abs(p[2][3][0]-replay.time())<Math.abs((m?.[2][3][0]??1e9)-replay.time())?p:m,null);if(q&&Math.abs(q[2][3][0]-replay.time())<.6)for(const[c,l]of[[C('--bg'),5],[C('--ink'),2.5]]){g.strokeStyle=c;g.lineWidth=l;g.beginPath();g.arc(q[0],q[1],8,0,7);g.stroke()}}
  return l}
/** Dots are small and need clearer colours than cells with a number inside. */
const vivid=t=>{const s=lightLook()?[[30,90,190],[20,140,150],[60,150,60],[200,140,0],[200,40,30]]:[[80,140,255],[60,205,215],[110,215,110],[250,205,60],[255,95,75]];return`rgb(${blend(s,t)})`}
function table(R){
  const m=S.grid?journal.usable().find(m=>String(m.id)===String(S.grid)):null,say=[];let C,Rw,cap,cellAt,xs,ys
  if(m){const v=view(m),ax_=journal.axisOf(m);C=v.C;Rw=v.R;xs=[...Array(C).keys()].map(c=>ax(v.col).f(v.col.raw[c]));ys=[...Array(Rw).keys()].map(r=>v.row?ax(v.row).f(v.rowRaw(r)):'');const at=new Map;for(let r=0;r<Rw;r++)for(let c=0;c<C;c++)at.set(v.idx(r,c),[r,c]);cellAt=p=>{if(p[1][1]<400||!journal.fits(m,p[1]))return null;const i=journal.cellOf(m,ax_,p[1]);return i<0?null:[...at.get(i),i]};cap=v.row?shortUnit(v.row):''}
  else{const X=by(S.x),Y=by(S.y),good=R.out.filter(p=>typeof val(p,S.x)==='number'&&typeof val(p,S.y)==='number'),a=range(good.map(p=>val(p,S.x))),b=range(good.map(p=>val(p,S.y))),cut=(l,h,n)=>{const t=nice(l,h,n),s=t[1]-t[0]||1;return t.length>1?t:[l-s/2,l+s/2]};if(!good.length)return[];const tx=cut(...a,11),ty=cut(...b,13),near=(t,v)=>{let k=0;for(let i=1;i<t.length;i++)if(Math.abs(t[i]-v)<Math.abs(t[k]-v))k=i;return k};C=tx.length;Rw=ty.length;xs=tx.map(v=>+v.toFixed(3));ys=ty.map(v=>+v.toFixed(3));cellAt=p=>{const x=val(p,S.x),y=val(p,S.y);return typeof x==='number'&&typeof y==='number'?[near(ty,y),near(tx,x)]:null};cap=Y.n+' ↓'}
  const n=new Array(C*Rw).fill(0),sum=n.slice(),one=[],id=[];for(const p of R.out){const z=S.z===''||S.z==='n'?1:zOf(p);if(z===null)continue;const c=cellAt(p);if(!c)continue;const i=c[0]*C+c[1];n[i]++;sum[i]+=z;id[i]=c[2];one.push([0,0,z,p[0]])}
  const count=S.z===''||S.z==='n',v=n.map((k,i)=>k?count?k:sum[i]/k:null),have=v.filter(x=>x!==null),[lo,hi]=have.length?count?[0,range(have)[1]]:scale(have):[0,1],d=count?0:by(S.z).d
  const body=el('tbody');for(let r=0;r<Rw;r++){const tr=el('tr',{},el('th',{textContent:ys[r]}));for(let c=0;c<C;c++){const i=r*C+c,td=el('td');if(v[i]!==null){td.textContent=(S.m!==''&&!count&&v[i]>0?'+':'')+v[i].toFixed(d);td.style.background=heat((v[i]-lo)/(hi-lo||1));td.title=`Точек: ${n[i]}`;td.classList.toggle('few',n[i]<3);if(m)td.onclick=()=>journal.showCell(m,id[i])}tr.append(td)}body.append(tr)}
  $('stTable').replaceChildren(el('thead',{},el('tr',{},el('th',{textContent:cap}),...xs.map(x=>el('th',{textContent:x})))),body);return one}
function say(R,l){
  const z=S.z!==''&&S.z!=='n'?l.map(p=>p[2]):[],mean=a=>a.reduce((s,x)=>s+x,0)/a.length,parts=[`Точек ${l.length} из ${R.all}.`]
  if(z.length){const m=mean(z),d=by(S.z).d,sd=Math.sqrt(mean(z.map(x=>(x-m)**2)));parts.push(`${zName()}: в среднем ${m.toFixed(d)}, разброс ±${sd.toFixed(d)}.`)}
  if(S.mode==='dots'&&l.length>20){const a=l.map(p=>p[0]),b=l.map(p=>p[1]),ma=mean(a),mb=mean(b),c=mean(a.map((x,i)=>(x-ma)*(b[i]-mb)))/Math.sqrt(mean(a.map(x=>(x-ma)**2))*mean(b.map(x=>(x-mb)**2)));if(Number.isFinite(c))parts.push(`Связь осей ${c.toFixed(2)} (1 или −1: одна прямо зависит от другой, 0: не зависит).`)}
  if(journal.mapMismatch())parts.push(journal.mapMismatch());if(R.late)parts.push('Задержка лямбды учтена.');if(journal.sel())parts.push('Взят выделенный участок журнала.');if(S.mode==='cells'&&S.grid)parts.push('Щелчок открывает ячейку карты.');else if(S.mode==='dots')parts.push('Щелчок по точке ставит повтор на этот момент.');$('stSay').textContent=parts.join(' ')}
/** Readings this recording does not have are grey, and a colour that is not there gives way to one that is. */
function present(){const d=journal.data(),s=Math.max(1,Math.floor(d.length/200)),has=k=>{for(let i=0;i<d.length;i+=s)if(typeof d[i][k]==='number')return true;return false},ok=new Set(VARS().filter(v=>has(v.k)).map(v=>v.k));for(const id of['stX','stY','stZ','stMinus'])for(const o of $(id).options)if(o.value!==''&&o.value!=='n')o.disabled=d.length>0&&!ok.has(+o.value)
  if(!d.length)return;const one=(p,l)=>{if(typeof S[p]==='number'&&!ok.has(S[p])){S[p]=l.find(k=>ok.has(k))??'';return true}};if([one('x',[1]),one('y',[2,10,5]),one('z',[4,5,10]),one('m',[])].some(Boolean)){key='';options();present()}}
let opts='',seenLog=''
studyTick=()=>{
  if(!seen('study'))return;const a=journal.get(),o=[block.id,maps.length,a.id,a.block,a.unit,journal.mapMismatch()].join('|');if(o!==opts){opts=o;options();seenLog='';key=''}
  noRec($('stNone'),journal.live()&&!state.recording&&state.source==='none'&&journal.data().length<2,seen('log'));if($('study').classList.contains('empty')){key='';return}
  const l=a.id+(journal.live()?Math.floor(state.seq/40):'');if(l!==seenLog){seenLog=l;present()}
  const b=$('stDots').parentElement,k=[a.id,journal.live()?Math.floor(state.seq/6):'',journal.sel(),JSON.stringify(S),b.clientWidth,b.clientHeight,look,paint,replay.on()?replay.time().toFixed(1):'',swapped,block.id].join('|');if(k===key)return;key=k
  const R=rows();say(R,(S.mode==='dots'?dots(R):table(R))||[])}
$('stDots').onclick=e=>{const q=pts.reduce((m,p)=>{const d=Math.hypot(p[0]-e.offsetX,p[1]-e.offsetY);return d<(m?.d??14)?{d,p}:m},null);if(q&&!journal.live())replay.seek(q.p[2][3][0])}
$('stDots').onpointermove=e=>{const q=pts.reduce((m,p)=>{const d=Math.hypot(p[0]-e.offsetX,p[1]-e.offsetY);return d<(m?.d??14)?{d,p}:m},null);$('stDots').title=q?`${by(S.x).n} ${q.p[2][0].toFixed(by(S.x).d)}, ${by(S.y).n} ${q.p[2][1].toFixed(by(S.y).d)}`+(S.z===''||S.z==='n'?'':`, ${zName()} ${q.p[2][2].toFixed(by(S.z).d)}`)+`, ${q.p[2][3][0].toFixed(1)} с`:''}
})()
