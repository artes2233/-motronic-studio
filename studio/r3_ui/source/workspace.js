(function() {
  "use strict";
  const $=id=>document.getElementById(id);
  const x=$("ms-workspace-data");
  if(!x)return;
  const cfg=JSON.parse(x.textContent);
  const tree=$("ms-tree-items"), search=$("ms-tree-filter"), mapPicker=$("ms-map-picker"), extra=$("ms-map-workspace-extra"),
    svgMain=$("ms-map-plot"), view2=$("ms-map-2d-view"), view3=$("ms-map-3d-view"), view3svg=$("ms-workspace-svg3"),
    deltaView=$("ms-map-delta-view"),deltaTable=$("ms-map-delta-table"),yaw=$("ms-map-yaw"), yawText=$("ms-map-yaw-label"), diffStatus=$("ms-bin-details"), binStatus=$("ms-bin-status"), diffTable=$("ms-bin-diff-table");
  let bins=[null,null],gens=[0,0],view="2d",note="",prevMap=null,delta=null;
  const btns=new Map();
  const chosen=()=>cfg.maps.find(m=>m.id===mapPicker.value)||cfg.maps[0];
  const make=(tag,t)=>{const e=document.createElement(tag);if(t!==undefined)e.textContent=String(t);return e;};
  const draw=(el,tag,attrs,text)=>{const q=document.createElementNS("http://www.w3.org/2000/svg",tag);for(const k of Object.keys(attrs))q.setAttribute(k,String(attrs[k]));if(text!==undefined)q.textContent=String(text);el.appendChild(q);};
  const profile=b=>b?b.p?.title||"неизвестный профиль":"не выбран";
  const dec=(a,b)=>a===b?"0":String(a-b);
  function renderTree(){
    tree.replaceChildren();btns.clear();
    const query=String(search.value||"").trim().toUpperCase().replace(/^0X/,"");
    const maps=cfg.maps.filter(m=>(m.header+" "+m.index+" "+m.rank+" "+m.tags.join(" ")).toUpperCase().includes(query));
    for(const rank of ["1D","2D"]){
      const rows=maps.filter(m=>m.rank===rank);
      if(!rows.length)continue;
      const group=make("details");group.open=true;group.appendChild(make("summary",rank+" · "+rows.length));
      for(const m of rows){
        const button=make("button",String(m.index).padStart(2,"0")+"  "+m.header+"  "+m.shape.join("×"));
        button.type="button";button.dataset.mapId=m.id;
        button.setAttribute("title",(m.tags.length?m.tags.join(" · ")+" · ":"")+"RAW · только чтение");
        button.setAttribute("aria-pressed",String(chosen().id===m.id));
        if(m.archive_hits!==null){
          const chip=make("span","архив "+m.archive_hits);chip.className="ms-archive-hit";
          chip.setAttribute("title","Только подтверждённые архивные совпадения. Не живой счётчик.");button.appendChild(chip);
        }
        button.addEventListener("click",()=>{
          mapPicker.value=m.id;mapPicker.dispatchEvent(new Event("change"));
          $("ms-tab-maps").click();sync();
        });
        group.appendChild(button);btns.set(m.id,button);
      }
      tree.appendChild(group);
    }
    $("ms-tree-count").textContent="Показано "+maps.length+" из "+cfg.maps.length;
  }
  function render3(m){
    view3svg.replaceChildren();
    const nx=m.x?.length,ny=m.y?.length;
    if(m.rank!=="2D"||nx<2||ny<2||nx*ny!==m.cells.length)return;
    const phi=Number(yaw.value)*Math.PI/180,c=Math.cos(phi),s=Math.sin(phi);
    const ax=m.x.at(-1)-m.x[0],ay=m.y.at(-1)-m.y[0];
    if(!ax||!ay)return;
    const z0=Math.min(...m.cells),z1=Math.max(...m.cells),zr=(z1-z0)||1;
    const p=(row,col,value)=>{
      const x=(m.x[col]-m.x[0])/ax-0.5,y=(m.y[row]-m.y[0])/ay-0.5;
      const u=c*x-s*y,v=s*x+c*y,z=(value-z0)/zr;
      return [380+u*350,173+v*108-z*123];
    };
    for(let row=0;row<ny;row++){
      const ps=[];
      for(let col=0;col<nx;col++)ps.push(p(row,col,m.cells[row*nx+col]).map(n=>n.toFixed(2)).join(","));
      draw(view3svg,"polyline",{points:ps.join(" "),stroke:"#1b62af","stroke-width":2.5,fill:"none","data-surface":"row"});
    }
    for(let col=0;col<nx;col++){
      const ps=[];
      for(let row=0;row<ny;row++)ps.push(p(row,col,m.cells[row*nx+col]).map(n=>n.toFixed(2)).join(","));
      draw(view3svg,"polyline",{points:ps.join(" "),stroke:"#158274","stroke-width":1.9,fill:"none","data-surface":"col"});
    }
    draw(view3svg,"text",{x:17,y:23,"font-size":18,fill:"#234969"},"B25 · "+m.header+" · "+ny+" × "+nx+" узлов RAW");
    draw(view3svg,"text",{x:17,y:254,"font-size":15,fill:"#3f566c"},"Оси: "+m.names.join(" / ")+" (RAW) · Z "+z0+"…"+z1);
  }
  function heatTable(){
    for(const t of ($("ms-map-table").children||[])){
      for(const b of (t.children||[]))if(b.tagName==="TBODY"){
        for(const row of b.children||[])for(const td of row.children||[])if(td.tagName==="TD"){
          const q=Number(td.textContent);
          if(Number.isFinite(q)&&td.getAttribute("class")!=="ms-active")td.style.backgroundColor="hsl("+Math.round(216-207*q/255)+" 69% 89%)";
        }
      }
    }
  }
  function renderDelta(){
    deltaTable.replaceChildren();
    if(!delta)return;
    deltaTable.appendChild(make("p","Δ RAW = BIN 1 − BIN 2; оси идентичны. Только чтение."));
    const m=chosen(),nx=m.x.length,ny=m.y?.length||1;
    if(nx*ny!==delta.c.length)return;
    const t=make("table"),head=make("thead"),body=make("tbody"),h=make("tr");
    for(const q of [m.names.join(" / "),...m.x])h.appendChild(make("th",q));
    head.appendChild(h);t.appendChild(head);
    for(let y=0;y<ny;y++){
      const tr=make("tr");tr.appendChild(make("th",m.y?m.y[y]:"RAW"));
      for(let i=0;i<nx;i++){
        const v=delta.c[y*nx+i],td=make("td",v>0?"+"+v:v);
        td.style.backgroundColor=v===0?"#eef2f6":v>0?"hsl(24 80% "+Math.max(72,95-Math.abs(v)/3)+"%)":"hsl(208 74% "+Math.max(72,95-Math.abs(v)/3)+"%)";
        tr.appendChild(td);
      }
      body.appendChild(tr);
    }
    t.appendChild(body);deltaTable.appendChild(t);
  }
  function applyView(){
    const m=chosen(),m3=m.rank==="2D"&&m.x?.length>1&&m.y?.length>1;
    view3.disabled=!m3;
    deltaView.disabled=!delta;
    if((view==="3d"&&!m3)||(view==="delta"&&!delta))view="2d";
    const v=view==="3d",vd=view==="delta";
    svgMain.hidden=v||vd;view3svg.hidden=!v;yaw.hidden=!v;yawText.hidden=!v;
    $("ms-map-table").hidden=vd;deltaTable.hidden=!vd;
    view2.setAttribute("aria-pressed",String(!v&&!vd));view3.setAttribute("aria-pressed",String(v));
    deltaView.setAttribute("aria-pressed",String(vd));
    $("ms-map-3d-note").textContent=vd?"Δ разрешена только для известных профилей с совпадающими RAW-осями.":v?"Поверхность подтверждённых RAW-узлов B25. Это не физические единицы и не живой трекинг.":
      (m3?"2D: выбранный ряд из таблицы.":"У одномерной структуры только 2D-график.");
    if(v)render3(m);else view3svg.replaceChildren();
    if(vd)renderDelta();else deltaTable.replaceChildren();
    heatTable();
  }
  function describeDiff(){
    diffTable.replaceChildren();delta=null;
    const [a,b]=bins;
    const fileText=t=>t?t.name+" · "+profile(t):"не выбран";
    const ident="BIN 1: "+fileText(a)+"; BIN 2: "+fileText(b)+".";
    binStatus.textContent=note||ident+(a&&b?" Различий: "+countBytes(a.bytes,b.bytes)+" из 32 768.":"");
    if(!a||!b){diffStatus.textContent=ident+" Для сравнения выбери оба файла.";applyView();return;}
    const total=countBytes(a.bytes,b.bytes);
    let base=ident+" Различий во всём BIN: "+total+" из 32 768.";
    if(!a.p||!b.p){
      diffStatus.textContent=base+" Профиль одного из файлов неизвестен, привязка различий к картам не делается.";applyView();return;
    }
    const i=chosen().index-1,l=a.p.entries[i],r=b.p.entries[i];
    if(!l||!r||l.index!==r.index||l.shape.join(",")!==r.shape.join(",")||l.count!==r.count){
      diffStatus.textContent=base+" В выбранном слоте различается геометрия; попарного сравнения ячеек нет.";applyView();return;
    }
    const la=a.bytes.slice(l.offset,l.offset+l.count),ra=b.bytes.slice(r.offset,r.offset+r.count);
    if(la.length!==l.count||ra.length!==r.count)throw new Error("BIN_CATALOG_RANGE");
    const axisSame=l.axes===r.axes;
    const m=chosen();
    const sameChosenGrid=JSON.stringify([...(m.y?[m.y]:[]),m.x])===l.axes;
    if(axisSame&&sameChosenGrid)delta={c:Array.from(la,(u,j)=>u-ra[j])};
    const changes=[];
    for(let x=0;x<la.length;x++)if(la[x]!==ra[x])changes.push([x+1,la[x],ra[x],dec(la[x],ra[x])]);
    const axisNote=axisSame?"Оси RAW совпадают.":"Оси RAW различаются; сравниваются позиции, не физические координаты.";
    diffStatus.textContent=base+" Слот "+l.index+" ("+l.header+"/"+r.header+"): "+changes.length+" из "+l.count+" RAW-ячеек. "+axisNote;
    applyView();
    if(!changes.length)return;
    const table=make("table"),thead=make("thead"),hr=make("tr"),tbody=make("tbody");
    for(const title of ["Позиция","BIN 1 RAW","BIN 2 RAW","Δ 1−2"])hr.appendChild(make("th",title));
    thead.appendChild(hr);table.appendChild(thead);
    for(const record of changes.slice(0,70)){
      const row=make("tr");for(const v of record)row.appendChild(make("td",v));tbody.appendChild(row);
    }
    table.appendChild(tbody);diffTable.appendChild(table);
    if(changes.length>70)diffTable.appendChild(make("p","Выведены первые 70 отличающихся ячеек."));
  }
  function countBytes(a,b){let n=0;for(let i=0;i<a.length;i++)n+=Number(a[i]!==b[i]);return n;}
  async function load(input,slot){
    const gen=++gens[slot],f=input.files?.[0];
    if(!f)return;
    note="Проверяю BIN "+String(slot+1)+"…";describeDiff();
    try{
      if(f.size!==32768)throw new Error("ожидаются 32 768 байт");
      const bytes=new Uint8Array(await f.arrayBuffer());
      if(bytes.length!==32768)throw new Error("размер источника изменился");
      if(!globalThis.crypto?.subtle)throw new Error("браузер не даёт вычислить SHA-256");
      const digest=Array.from(new Uint8Array(await globalThis.crypto.subtle.digest("SHA-256",bytes)),v=>v.toString(16).padStart(2,"0")).join("");
      if(gen!==gens[slot])return;
      const p=cfg.profiles[digest]||null;
      bins[slot]={bytes,digest,name:String(f.name).slice(0,160),p};
      note="";input.title="SHA-256 "+digest;describeDiff();
    }catch(e){
      if(gen!==gens[slot])return;
      note="BIN "+String(slot+1)+" отклонён: "+e.message+". Предыдущий файл не заменён.";describeDiff();
    }finally{if(gen===gens[slot])input.value="";}
  }
  function sync(){
    const m=chosen();
    for(const [id,b] of btns)b.setAttribute("aria-pressed",String(m.id===id));
    if(m.id!==prevMap){prevMap=m.id;describeDiff();}else heatTable();
  }
  search.addEventListener("input",renderTree);
  mapPicker.addEventListener("change",sync);$("ms-track-map").addEventListener("change",sync);
  if(typeof MutationObserver==="function"){
    const watch=new MutationObserver(sync);
    watch.observe($("ms-map-badge"),{childList:true,characterData:true,subtree:true});
  }
  $("ms-bin-primary").addEventListener("change",()=>void load($("ms-bin-primary"),0));
  $("ms-bin-compare").addEventListener("change",()=>void load($("ms-bin-compare"),1));
  const openLive=()=>{$("ms-tab-logger").click();$("ms-live-mode-current").click();};
  $("ms-workspace-open-log").addEventListener("click",openLive);
  $("ms-dock-open-live").addEventListener("click",openLive);
  view2.addEventListener("click",()=>{view="2d";applyView();});
  view3.addEventListener("click",()=>{if(!view3.disabled){view="3d";applyView();}});
  deltaView.addEventListener("click",()=>{if(!deltaView.disabled){view="delta";applyView();}});
  yaw.addEventListener("input",()=>{if(view==="3d")render3(chosen());});
  renderTree();sync();
})();
