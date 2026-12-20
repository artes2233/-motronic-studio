(() => {
  "use strict";
  const key=document.querySelector('meta[name="m31-composed-key"]').content;
  const panel=globalThis.M31CombinedEnginePreflight.mount();
  const identity={profile:"STOCK_B25_R3_ZERO_START_THEN_PEDAL",
    rom_sha256:"57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822",
    mask_sha256:"5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"};
  let running=false,ended=false;
  async function request(path,method,body){
    const headers={"X-Composed-Key":key}, q={method,headers,cache:"no-store",credentials:"same-origin"};
    if(method==="POST"){headers["Content-Type"]="application/json";q.body=JSON.stringify(body);}
    const r=await fetch("/m31-engine/"+path,q);
    if(!r.ok)throw new Error("COMPOSED_REQUEST_NOT_ADMITTED");
    return r.json();
  }
  panel.attach({...identity,runtime:"SEPARATELY_REGISTERED_FRESH_NATIVE",send:async(which,body)=>{
    if(which!=="start"&&which!=="model-input")throw new Error("NOT_TYPED_ENGINE_ACTION");
    const v=await request(which,"POST",body);
    if(which==="start")running=true;
    return v;
  }});
  async function poll(){
    if(running&&!ended){
      try {
        const q=await request("status","GET");
        panel.view(q.view,q.offer);
        if(q.view.state==="CLOSED"||q.view.state==="HOLD")ended=true;
      }catch{panel.view(null,null);}
    }
    if(!ended)setTimeout(poll,125);
  }
  setTimeout(poll,125);
})();
