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
