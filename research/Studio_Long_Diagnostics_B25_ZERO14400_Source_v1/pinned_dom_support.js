function markupDom(html,scripts,meta){
 const ids=new Map(),saved=[],timers=[],draws=[],urls=new Map(),warnings=[];
 const listeners=new Map(),listens=new Map();let next=0;
 const emitter=m=>({addEventListener(k,f){if(!m.has(k))m.set(k,[]);m.get(k).push(f);},
   dispatchEvent(e){for(const f of m.get(e.type)||[])f(e);return true;}});
 class El {
   constructor(tag='div',attrs=''){
     this.tagName=tag.toUpperCase();this._id='';this.dataset={};this.attributes={};this._text='';
     this._v=attrs.match(/\bvalue="([^"]+)"/)?.[1]||'';
     this.hidden=/(^|\s)hidden(\s|>|$)/.test(attrs);this.disabled=/(^|\s)disabled(\s|>|$)/.test(attrs);
     this.checked=/(^|\s)checked(\s|>|$)/.test(attrs);this.files=[];this.children=[];this.open=false;
     this.width=Number(attrs.match(/\bwidth="(\d+)"/)?.[1]??960);
     this.height=Number(attrs.match(/\bheight="(\d+)"/)?.[1]??260);
     const id=attrs.match(/\bid="([^"]+)"/)?.[1];if(id){A(!ids.has(id),'duplicate markup id');this.id=id;}
   }
   set id(v){this._id=String(v);ids.set(v,this);}get id(){return this._id;}
   set value(v){this._v=String(v);}get value(){return this._v;}
   set textContent(s){this._text=String(s);this.children=[];}get textContent(){return this._text+this.children.map(x=>x.textContent).join('');}
   append(...e){this.children.push(...e);}
   replaceChildren(...e){this._text='';this.children=e;}
   getContext(){return {clearRect:()=>draws.push(this.id+':clear'),stroke(){},fill(){},beginPath(){},
      moveTo(){},lineTo(){},fillRect(){},fillText(){},arc:(x,y)=>draws.push([this.id,x,y])};}
   getBoundingClientRect(){return {left:0,top:0,width:this.width,height:this.height};}
   setAttribute(k,v){this.attributes[k]=String(v);}
   async click(){A(!this.disabled,'disabled button '+this.id);
     if(this.tagName==='A'){saved.push({name:this.download,blob:urls.get(this.href)});return;}
     return this.onclick?.();}
 }
 const markup=html.replace(/<script[^>]*>[\s\S]*?<\/script>/g,'');
 for(const [,t,at] of markup.matchAll(/<([a-z][a-z0-9]*)\b([^>]*\bid="[^"]+"[^>]*)>/gi))new El(t,at);
 for(const [,at,s] of scripts.filter(a=>a[1].includes('application/json'))){const j=new El('script',at);j.textContent=s;}
 const $=id=>{const e=ids.get(id);A(e,'missing actual Studio element '+id);return e;};
 const draft=markup.match(/<select id="oneDraft"[^>]*>\s*<option value="([0-9]+)">/);
 A(draft);$('oneDraft').value=draft[1];
 const document={getElementById:$,createElement:t=>new El(t),querySelector(sel){
    return sel==='meta[name="m405-local-token"]'?{content:meta}:null;},...emitter(listens)};
 class Event{constructor(type,opts={}){this.type=type;this.detail=opts.detail;}}
 class TestURL extends URL {
    static createObjectURL(b){const u='blob:loopback-qa/'+ ++next;urls.set(u,b);return u;}
    static revokeObjectURL(u){urls.delete(u);}
 }
 const window=emitter(listeners);
 return {$,saved,timers,window,Event,globals:{document,window,Event,CustomEvent:Event,
   TextDecoder,TextEncoder,Blob,DecompressionStream,Uint8Array,ArrayBuffer,
   crypto:webcrypto,URL:TestURL,
   console:{warn:(...x)=>warnings.push(x.join(' ')),error:(...x)=>warnings.push(x.join(' ')),log(){}},
   location:{origin},setTimeout(){return 1;},
   setInterval(fn,period){timers.push({fn,period});return timers.length;}}};
}
