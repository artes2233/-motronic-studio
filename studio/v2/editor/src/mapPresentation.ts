import type {Table} from './project'
/** Presentation only. Never changes the catalogue, axes, formulas or write targets. */
export const categoryOrder=['Fuel','Ignition','Idle & IAC','Start','Lambda & EVAP','MAF & TPS','Accel & Decel','Other (RAW)']
export const categoryNames:Record<string,string>={Fuel:'Топливо',Ignition:'Зажигание','Idle & IAC':'Холостой ход',Start:'Пуск','Lambda & EVAP':'Лямбда','MAF & TPS':'Датчики','Accel & Decel':'Переходные режимы','Other (RAW)':'Другие карты'}
export function mapCategory(m:Pick<Table,'title'|'category'>){
 const t=m.title
 if(/пуск|прокрутк|Cranking|Afterstart/i.test(t))return 'Start'
 if(/Фаза впрыска|Топливн|форсун|впрыск|обогащ/i.test(t))return 'Fuel'
 if(/УОЗ|зажиган|Ignition|Dwell/i.test(t))return 'Ignition'
 if(/Idle|IAC|холост|ХХ/i.test(t))return 'Idle & IAC'
 if(/Lambda|Closed Loop|Лямбда/i.test(t))return 'Lambda & EVAP'
 if(/ПХХ|Overrun|Fuel Restore|Fuel Cut/i.test(t))return 'Accel & Decel'
 return m.category
}
export function mapName(m:Pick<Table,'title'|'index'>,custom?:string){
 let t=custom||m.title
 const phrases:[RegExp,string][]=[
  [/Correction vs TPS.*$/i,'Коррекция по положению дросселя'],
  [/Closed Loop \/ Lambda Map/gi,'Карта лямбда-регулирования'],
  [/IAC Duty Cycle on Overrun/i,'Управление клапаном ХХ при торможении'],
  [/IAC Duty Cycle \(Normal\)/i,'Управление клапаном холостого хода'],
  [/Target Idle RPM \(A\/C On\).*$/i,'Целевые обороты ХХ · кондиционер'],
  [/Target Idle RPM \(Drive \/ A\/T\).*$/i,'Целевые обороты ХХ · АКПП'],
  [/Target Idle RPM \(Fast \/ Afterstart\).*$/i,'Целевые обороты после пуска'],
  [/KAT \/ Overrun RPM Curve.*$/i,'Обороты при торможении · катализатор'],
  [/Curve vs ECT.*$/i,'Кривая по температуре ОЖ · назначение не уточнено'],
  [/Curve vs RPM.*$/i,'Кривая по оборотам · назначение не уточнено'],
  [/Curve vs (?:varC9|D4).*$/i,'Кривая по внутреннему параметру · назначение не уточнено'],
  [/Lambda (\d+)/gi,'Лямбда · параметр $1'],
  [/Фаза впрыска D9:/g,'Фаза впрыска:'],
  [/Порог ветвления D4 \/ CD/g,'Порог ветвления по температуре и оборотам'],
  [/Вклад в 46D0/g,'Внутренняя коррекция · назначение не уточнено'],
  [/Накопитель по C9/g,'Накопитель внутреннего параметра'],
  [/Расчёт 0x44D6.*$/g,'Расчёт внутреннего параметра · назначение не уточнено'],
  [/Поправка 0x4662 в рабочем режиме.*$/g,'Коррекция нагрузки · рабочий режим'],
  [/Поправка 0x4662 при .*$/g,'Коррекция нагрузки · пороговый режим'],
  [/Поправка нагрузки\/сглаживания .*$/g,'Сглаживание нагрузки на холостом ходу'],
  [/Переходная\/пусковая поправка.*#([12])$/g,'Переходная пусковая коррекция № $1'],
  [/Коррекция горячего пуска по 0xD1 #2/g,'Коррекция горячего пуска · внутренний параметр'],
  [/\([^)]*(?:0x|rB|r27|RAW|Dead Time|Cranking|Idle Fuel|WOT|RPM|LOAD|Idle Ignition|Dwell|IAT|ECT|Fuel Restore|Fuel Cut)[^)]*\)/gi,''],
  [/0x[0-9a-f]+/gi,'внутреннего параметра'],
  [/\bIAT\b/g,'температуре воздуха'],[/\bECT\b/g,'температуре ОЖ'],[/\bRPM\b/g,'оборотам'],
 ]
 for(const [re,value]of phrases)t=t.replace(re,value)
 return t.replace(/\s+/g,' ').trim()
}
export const cellCount=(n:number)=>n+' '+(n%10===1&&n%100!==11?'ячейка':n%10>=2&&n%10<=4&&(n%100<12||n%100>14)?'ячейки':'ячеек')
