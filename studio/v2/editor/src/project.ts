import type {Dme31Catalog} from './dme31Data'
import {MapDef} from '../shared/types'
import {calcSum16} from '../shared/math'
import {exportXdf} from '../server/xdf'
export type Table=MapDef & {tag:string;legacy:boolean}
declare global {interface Window {MO:{zeroCalArchive?:unknown,dme31Catalog:Dme31Catalog,engine:string,maps:Table[],scalars:[string,string,number,number][],archive:string,coverage:string,sha:string,bin:string}; STUDIO_KEY:string}}
export const {maps,scalars,archive,coverage,sha,bin}=window.MO
export const stock=Uint8Array.from(atob(bin),c=>c.charCodeAt(0))
export const hex=(x:number,w=4)=>x.toString(16).toUpperCase().padStart(w,'0')
export const addresses=maps.flatMap(m=>Array.from({length:m.rows*m.cols},(_,i)=>m.dataAddr+i))
const allowed=new Set(addresses)
export function check(ok:unknown,msg:string):asserts ok{if(!ok)throw Error(msg)}
check(stock.length===32768&&allowed.size===1565&&scalars.length===51&&maps.length===99,'Повреждён каталог B25')
export function bytesOf(b:Uint8Array){
 check(b.length===32768||b.length===65536,'Нужен BIN 32 КБ или 64 КБ')
 if(b.length===65536)check(b.subarray(0,32768).every((x,i)=>x===b[i+32768]),'Банки 64 КБ различаются. Образ не изменён.')
 return b.slice(0,32768)
}
export function isProject(b:Uint8Array){return b.length===32768&&b.every((x,i)=>x===stock[i]||allowed.has(i)||i===0x799c||i===0x799d)}
export function corrected(bytes:Uint8Array){
 check(isProject(bytes),'Допустим только профиль B25')
 const b=bytes.slice(),sum=calcSum16(b,0x6a00,0x799b)
 b[0x799c]=sum>>8;b[0x799d]=sum&255;return b
}
export function project(bytes:Uint8Array){
 return JSON.stringify({format:'Studio2/B25/1',sha,patch:addresses.filter(i=>bytes[i]!==stock[i]).map(i=>[i,bytes[i]])},null,1)
}
export function restore(s:string){
 const p=JSON.parse(s),b=stock.slice(),seen=new Set()
 check(p.format==='Studio2/B25/1'&&p.sha===sha&&Array.isArray(p.patch)&&p.patch.length<=1565,'Чужой проект или версия')
 for(const a of p.patch){
  check(Array.isArray(a)&&a.length===2&&allowed.has(a[0])&&!seen.has(a[0])&&Number.isInteger(a[1])&&a[1]>=0&&a[1]<=255,'Повтор или неверная ячейка')
  seen.add(a[0]);b[a[0]]=a[1]
 }
 return b
}
export function download(name:string,data:string|Uint8Array){
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([typeof data==='string'?data:new Uint8Array(data)]));a.download=name;a.click()
 setTimeout(()=>URL.revokeObjectURL(a.href),4000)
}
export function xdf(labels:Record<number,string>){return exportXdf(maps.map(m=>({...m,title:labels[m.index]||m.title})),'Studio 2 / B25 RAW',0x6a00,0x799b,0x799c)}
export function readNames(text:string){
 check(!/<!DOCTYPE/i.test(text),'XDF с DTD не поддерживается')
 const xml=new DOMParser().parseFromString(text,'application/xml')
 check(!xml.querySelector('parsererror'),'Повреждённый XML')
 const out:Record<number,string>={}
 for(const t of xml.querySelectorAll('XDFTABLE')){
  const a=t.querySelector('XDFAXIS[id="z"] EMBEDDEDDATA'),name=t.querySelector('title')?.textContent?.trim()
  if(!a||!name)continue
  const m=maps.find(x=>x.dataAddr===Number(a.getAttribute('mmedaddress'))&&x.rows===Number(a.getAttribute('mmedrowcount')||1)&&x.cols===Number(a.getAttribute('mmedcolcount')||1)&&x.bits===Number(a.getAttribute('mmedelementsizebits')))
  if(m)out[m.index]=name.slice(0,90)
 }
 check(Object.keys(out).length,'Нет совпадений адреса и геометрии B25');return out
}
export const evidence=coverage.trim().split(/\r?\n/).slice(1).map(s=>s.split(','))
export const totals=maps.map(m=>evidence.filter(r=>r[8]===m.tag).reduce((a,x)=>a+Number(x[11]),0))
export const groups:Record<string,string>={'Fuel':'Топливо','Ignition':'Зажигание','Idle & IAC':'Холостой ход','MAF & TPS':'Датчики','Accel & Decel':'Переходные режимы','Lambda & EVAP':'Смесь и коррекции','Other (RAW)':'Другие карты'}
