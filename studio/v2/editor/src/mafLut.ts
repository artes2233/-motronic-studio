// Stock B25 separate ROM table, not one of the 99 pointer-directory maps.
// Source witness: KB44 KB28_Independent_Verification, DA4E..DAE4;
// voltage is the DME31 STATUS_LMM_VOLT display scale, not kg/h.
export const MAF_OFFSET=0x6bfc
export function mafLut(rom:ArrayLike<number>){
 if(rom.length!==32768)throw Error('Для таблицы нужен эталонный B25 размером 32 КБ')
 return Array.from({length:256},(_,i)=>{
  const offset=MAF_OFFSET+2*i,low=rom[offset],high=rom[offset+1]
  if(!Number.isInteger(low)||!Number.isInteger(high)||low<0||low>255||high<0||high>255)throw Error('Недопустимые байты таблицы ДМРВ')
  const adc=4*i
  return {index:i,address:offset+0x8000,code:low+256*high,adc,voltage:1.899+.003175*adc,lastVoltage:1.899+.003175*(adc+3)}
 })
}

// Mirrors the host model's .NET Math.Round (ties-to-even) in ApproxM50.RawNow.
// This is a model input preview, not an ECU memory read.
export function mafAdcFromModelVolts(volts:number){
 if(!Number.isFinite(volts))return null
 const x=(volts-1.899)/.003175,f=Math.floor(x)
 const nearest=x-f===.5?f+(f%2!==0?1:0):Math.round(x)
 return Math.max(0,Math.min(1023,nearest))
}
export function mafRowFromAdc(adc:number){
 return Number.isInteger(adc)&&adc>=0&&adc<=1023?adc>>2:null
}
