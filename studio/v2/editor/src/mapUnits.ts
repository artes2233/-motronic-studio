// B25/7951 presentation only: do not use these transforms to write ROM bytes.
export type Scale={k:number,b:number,unit:string,decimals:number}
export type ViewScale=Scale & {label:string,proof:'B25_DME31'|'XDF_HYPOTHESIS'|'USER'}
export type ViewMode='verified'|'raw'|'user'|'xdf-angle'|'xdf-ratio'|'xdf-offset'
const byte=(x:number)=>Number.isInteger(x)&&x>=0&&x<=255
export const rpmCd=(x:number)=>byte(x)?x*40:null
export const angleAe=(x:number)=>byte(x)?78-.75*x:null
export function axisView(varId:number|null|undefined,raw:number[],mode:ViewMode){
 if(mode!=='raw'&&varId===0xcd&&raw.every(byte))return {label:'Обороты, об/мин',short:'об/мин',values:raw.map(x=>rpmCd(x)!),source:'B25 CD × 40 · шкала DME31, подтверждена в архиве VM'}
 if(varId===null||varId===undefined)return {label:'Без оси',short:'—',values:raw,source:'Ось отсутствует в структуре карты'}
 const a=varId.toString(16).toUpperCase().padStart(2,'0')
 return {label:'Код '+a,short:a,values:raw,source:'Код оси, физическая шкала не подтверждена'}
}
export function choices(tag:string,user?:Scale):ViewMode[]{
 const list:ViewMode[]=['verified','raw']
 if(user)list.push('user')
 if(tag==='F425'||tag==='F337')list.push('xdf-angle')
 if(tag==='F0FC')list.push('xdf-ratio','xdf-offset')
 return list
}
export const label:Record<ViewMode,string>={verified:'Подтверждённые единицы',raw:'RAW',user:'Шкала пользователя','xdf-angle':'XDF: поправка, °','xdf-ratio':'XDF: коэффициент X/128','xdf-offset':'XDF: поправка X−128'}
export function cellView(tag:string,requested:ViewMode,user?:Scale):ViewScale|null{
 const mode=choices(tag,user).includes(requested)?requested:'verified'
 switch(mode){
 case 'user':return user?{...user,label:'Шкала пользователя',proof:'USER'}:null
 case 'xdf-angle':return {k:.75,b:-22.5,unit:'° XDF',decimals:2,label:'Гипотеза XDF: вклад карты, не конечный УОЗ',proof:'XDF_HYPOTHESIS'}
 case 'xdf-ratio':return {k:1/128,b:0,unit:'× XDF',decimals:3,label:'Гипотеза XDF: X/128, не AFR и не длительность впрыска',proof:'XDF_HYPOTHESIS'}
 case 'xdf-offset':return {k:1,b:-128,unit:'ед. XDF',decimals:0,label:'Гипотеза XDF: X−128, не AFR и не длительность впрыска',proof:'XDF_HYPOTHESIS'}
 default:return null
 }
}
export const convert=(v:number,scale:Scale|null)=>scale?v*scale.k+scale.b:v
export const shown=(v:number,scale:Scale|null)=>scale?convert(v,scale).toFixed(scale.decimals):String(v)
