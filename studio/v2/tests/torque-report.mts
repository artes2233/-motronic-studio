import {holdout} from './torque-holdout.mts'
import {writeFileSync,mkdirSync} from 'node:fs'
import {join} from 'node:path'
const dir=process.argv[2];if(!dir)throw Error('Usage: node torque-report.mts OUTDIR')
mkdirSync(dir,{recursive:true})
for(const name of ['load','cut'] as const){
 const result=holdout(name),{rows,sums}=result
 const bands=[{key:'rpm',label:'Shaft speed (rpm)',c:'#58d4ea'},{key:'nm',label:'Combustion / brake torque (N·m)',c:'#f9c167'},{key:'chemicalStep',label:'Fuel / combustion energy (J per 40 ms)',c:'#9999ff'}] as const
 const top=[52,172,292],L=78,R=870,path=(k:keyof typeof rows[0],m:number,y0:number)=>rows.map((r,i)=>(i?'L':'M')+(L+i*(R-L)/(rows.length-1)).toFixed(1)+' '+(y0+75-Number(r[k])/m*65).toFixed(1)).join(' ')
 let svg='<svg xmlns="http://www.w3.org/2000/svg" width="900" height="420" viewBox="0 0 900 420"><rect width="900" height="420" fill="#101a22"/><g font-family="sans-serif" fill="#e5f1f5"><text x="20" y="26" font-size="16">PARAMETERIZED MODEL · '+(name==='load'?'Fixed pedal, brake step and release':'Independent fuel and spark loss')+'</text>'
 for(let i=0;i<bands.length;i++){
  const v=bands[i],overlay=i===1?'brake':i===2?'combustionStep':null
  const m=Math.ceil(Math.max(...rows.map(r=>Math.max(r[v.key],overlay?r[overlay]:0)))/5)*5||1,y=top[i]
  svg+='<text x="22" y="'+y+'">'+v.label+'</text><path d="M'+L+' '+(y+10)+' V'+(y+75)+' H'+R+'" fill="none" stroke="#637887"/><text x="18" y="'+(y+18)+'">'+m+'</text><text x="53" y="'+(y+75)+'">0</text>'
  svg+='<path d="'+path(v.key,m,y)+'" fill="none" stroke="'+v.c+'" stroke-width="2"/>'
  if(overlay)svg+='<path d="'+path(overlay,m,y)+'" fill="none" stroke="#53d7a7" stroke-width="2" stroke-dasharray="4 2"/>'
 }
 svg+='<text x="60" y="390">0</text><text x="416" y="390">8 s</text><text x="840" y="390">16 s</text><text x="20" y="411" font-size="12">Solid: speed, combustion torque, fuel energy. Dashed: brake torque, combustion work. No ECU/vehicle measurement.</text></g></svg>'
 writeFileSync(join(dir,name+'.svg'),svg+'\n')
 const sel=[0,99,110,124,149,199,210,224,225,249,349,399].map(i=>({frame:i,...rows[i]}))
 writeFileSync(join(dir,name+'.json'),JSON.stringify({source:result.source,frames:rows.length,stepMs:10,scenario:name,
 fixedPedal:rows[0].pedal,sums,strokes:sel},null,2)+'\n')
 const keys=Object.keys(rows[0]) as (keyof typeof rows[0])[]
 writeFileSync(join(dir,name+'.csv'),[keys.join(','),...rows.map(r=>keys.map(k=>typeof r[k]==='number'?Number(r[k]).toFixed(6):r[k]).join(','))].join('\n')+'\n')
 console.log(name,JSON.stringify(sums),[149,224,399].map(i=>rows[i].rpm))
}
