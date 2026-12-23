// Research-only virtual dyno bound. Neither efficiency nor friction is an OEM map.
export const FUEL_LHV_KJ_PER_G = 43;
const smooth=(n:number)=>{const z=Math.min(1,Math.max(0,n));return z*z*(3-2*z)};
export function balance(airGs:number,commandAfr:number,rpm:number,proposedNm:number,dragNm:number,
 pedal:number,ect:number,fuelCut:boolean,ceiling:number) {
 if(!Number.isFinite(ceiling)||ceiling<=0||ceiling>1)throw Error('invalid indicated efficiency ceiling');
 const omega=rpm*Math.PI/30;
 const fuelGs=fuelCut?0:airGs/commandAfr, fuelKw=fuelGs*FUEL_LHV_KJ_PER_G;
 const rawIndicatedKw=fuelCut?0:proposedNm*omega/1000;
 const weight=smooth((ect-55)/25)*smooth((pedal-3)/17)*smooth((rpm-1000)/800);
 const indicatedKw=rawIndicatedKw+weight*(Math.min(rawIndicatedKw,fuelKw*ceiling)-rawIndicatedKw);
 const indicatedNm=omega>0?indicatedKw*1000/omega:fuelCut?0:proposedNm;
 const frictionKw=dragNm*omega/1000;
 return {airGs,fuelGs,fuelKw,rawIndicatedKw,indicatedKw,indicatedNm,frictionKw,shaftKw:indicatedKw-frictionKw,weight};
}
