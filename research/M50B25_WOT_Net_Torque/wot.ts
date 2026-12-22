// E34 525i M50B25 (non-TU), warm virtual dyno only.
// 245 Nm at 4700 rpm, 141 kW at 5900 rpm are factory bulletin anchors.
// Other shape points and all part-throttle blending are model estimates.
const c=(x:number,l:number,h:number)=>Math.min(h,Math.max(l,x))
const smooth=(x:number)=>{const y=c(x,0,1);return y*y*(3-2*y)}
export const PEAK_POWER_TORQUE_NM=141000*60/(2*Math.PI*5900)
export const resistanceNm=(rpm:number)=>8+.016*rpm
export const netPowerKw=(rpm:number,netNm:number)=>netNm*rpm*(2*Math.PI/60)/1000
function hermite(x:number,x0:number,x1:number,y0:number,y1:number,d0:number,d1:number){
 const w=x1-x0,t=(x-x0)/w,t2=t*t,t3=t2*t
 return (2*t3-3*t2+1)*y0+(t3-2*t2+t)*w*d0+(-2*t3+3*t2)*y1+(t3-t2)*w*d1
}
export function warmNetReferenceNm(rpm:number){
 const r=c(rpm,0,6500), top=PEAK_POWER_TORQUE_NM
 if(r>=5900)return hermite(r,5900,6500,top,199,-top/5900,-.065)
 if(r>=4700)return hermite(r,4700,5900,245,top,0,-top/5900)
 const nodes=[[0,0],[1200,140],[2200,183],[3300,223],[4000,237],[4700,245]]
 for(let i=1;i<nodes.length;i++){
  const [x1,y1]=nodes[i], [x0,y0]=nodes[i-1]
  if(r<=x1)return i===nodes.length-1?hermite(r,x0,x1,y0,y1,(y1-y0)/(x1-x0),0):y0+(y1-y0)*(r-x0)/(x1-x0)
 }
 throw Error('reference bounds')
}
// Result is before the *same* modeled drag subtracted in shaft dynamics.
// Cold, low-speed and low-load modes retain their existing model.
export function calibratedGrossNm(previousGross:number,rpm:number,pedal:number,ect:number,air:number){
 const weight=smooth((pedal-75)/25)*smooth((rpm-1300)/900)*smooth((ect-55)/25)
 if(weight===0)return previousGross
 const density=c(293.15/(air+273.15),.85,1.12) // declared estimate, not an OEM map
 const newGross=warmNetReferenceNm(rpm)*density+resistanceNm(rpm)
 return previousGross+(newGross-previousGross)*weight
}
