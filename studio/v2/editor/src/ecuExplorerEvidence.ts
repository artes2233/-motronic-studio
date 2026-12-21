const REPO='https://github.com/artes2233/-motronic-studio/blob/'
const ALPHA6='599a8c39800f31cb4301da74217928db56db5ba0'
const COLD='5188043b45fe09f18330d090ce721ff9f1aaa833'
const FUEL='cf3ff498029e8e5c77d8a135f3bd8d2797e64523'
export const source=(commit:string,path:string)=>REPO+commit+'/'+path
export const sources={
 catalog:source(ALPHA6,'knowledge/kb44/README.md'),
 corpus:source(ALPHA6,'studio/v2/data/coverage.csv'),
 fields:source(ALPHA6,'studio/windows/v1.3.6/tests/fixtures/data/stock-scalars.json'),
 zero:source(COLD,'research/Alpha5_Cold_Catalog_Evidence/alpha5_catalog_result.json'),
 zeroNotes:source(COLD,'research/Alpha5_Cold_Catalog_Evidence/README_RU.md'),
 rpm:source(ALPHA6,'studio/v2/editor/src/mapUnits.ts'),
}
export type Proof={role:string;path:string;scope:string;condition:string;reference:string;reads:string;impact:string;units:string;effect:boolean;links:[string,string][]}
export const proofs:Record<string,Proof>={
 F0FC:{role:'Множитель в расчёте топлива',path:'F0FC → прочитанная ячейка → логическое топливное слово кадра 6040',
  scope:'B25 7951, Linux VM Alpha 5, 12 МГц, фиксированная лента. Это нативное виртуальное наблюдение, не Windows-сеанс.',
  condition:'Тестовое плато 3000 об/мин, 350 окон. Временная поправка +8 RAW только в B (150–249); A2 возврат к стоку.',
  reference:'F0FC-3000',
  reads:'77 сопоставимых пар чтений на этапе B. В A2 восстановились все 77 сопоставимых чтений. Это не полное число обращений.',
  impact:'77/77 логических слов изменились в B, 77/77 совпали с контролем в A2. Это причинный результат A/B/A в данном виртуальном сценарии.',
  units:'Ось CD: об/мин по CD × 40; D2 — код. Значения F0FC и слово 6040 остаются RAW: мс, мг, AFR и момент не подтверждены.',
  effect:true,links:[['Парный прогон F0FC-3000',source(FUEL,'research/Alpha5_Native_F0FC_ABA/native_f0fc_fixed_plateau.json')],['Границы методики Alpha 5',source(FUEL,'research/Alpha5_Native_F0FC_ABA/README_RU.md')]]},
 F425:{role:'Вклад карты в расчёт цели зажигания',
  path:'F425 → интерполированный Q8.8 → вычитание старшего байта (A3E6) → расчёт вместе с F337 → публикация AD',
  scope:'Штатный B25 7951, архив M13, только чтение. ADS/катушки и положение искры на валу не наблюдались.',
  condition:'M13, CD=66; два архивных случая D2=30/38. Встречаются ячейки F482 и F48E; во втором случае также F483/F48F.',
  reference:'M13-F425',
  reads:'Восстановлены нативные чтения тела и порядок потребителей. Интерполированный результат 17314 Q8.8 одинаков в двух случаях, несмотря на различия посещённых ячеек.',
  impact:'Путь вычисления до AD наблюдался. Этот архив не подменяет контролируемое изменение карты и не доказывает физический угол.',
  units:'Ось CD: об/мин по CD × 40; D2 и данные тела остаются кодами. Формула XDF для поправки не подтверждает градусы тела или конечный УОЗ.',
  effect:false,links:[['Проверка сохранённой трассы M13',source(ALPHA6,'research/F425_Stock_ReadOnly_Witness_v1/verify_f425.py')],['Независимый нативный аудит F425',source(ALPHA6,'research/F425_and_Configurable_Engine_Independent_Audit_v1/verify_f425_native.py')]]},
 EBFC:{role:'ДМРВ B25 · таблица преобразования входа',
  path:'Захваченное значение ADC0 → индекс ADC0 >> 2 → слово LE16 таблицы EBFC',
  scope:'Стоковый B25 7951. Отдельная таблица 256 × 1, не часть 99 карт каталога и не 52-е статическое поле.',
  condition:'Архив KB28 v35: ветка DA4E–DAE4. Сверка архивных строк ADC с ROM; это не режимы трекера A01.',
  reference:'KB28-ADC0',
  reads:'В архивной сверке показана зависимость индекса и кода; 6564 строки относятся к общей проверке ADC, не к счётчику чтений только ДМРВ.',
  impact:'Подтверждено преобразование кода ADC0 в 16-битный код таблицы. Нет доказательства расхода, изменения топлива или электрического сигнала на машине.',
  units:'Вольты относятся к шкале входа DME31; выход EBFC — код ЭБУ, не кг/ч. Указатель в панели ДМРВ — расчёт по входу модели, не свежая трасса.',
  effect:false,links:[['Независимая сверка KB28 v35',source(ALPHA6,'knowledge/kb44/sources/KB28_Independent_Verification/integrate.py')],['Отображение входной шкалы',source(ALPHA6,'studio/v2/editor/src/mafLut.ts')]]},
}
// Projection of public alpha5_catalog_result.json flags only. No ROM bytes, runtime logs or original run IDs.
const zeroObserved=new Set([1,2,3,4,5,6,8,9,10,13,14,15,16,17,18,22,26,27,28,29,30,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,48,49,50,51,52,53,54,55,57,58,59,60,61,62,63,64,65,66,67,68,69,70,71,72,73,74,75,78,79,80,81,82,83,84,85,86,87,89,90,92,93,94,95,96,97,98,99])
const zeroRestored=new Set([1,2,8,9,10,13,14,15,16,17,18,22,26,27,29,30,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,51,52,53,54,57,58,59,60,61,62,63,64,65,66,69,70,71,72,73,74,75,78,79,82,83,84,85,86,89,92,93,94,95,96,97,98,99])
const zeroDifferent=new Set([1,15,16,26,27,29,30,46,47,51])
export function zeroCal(id:number){
 return {naturalRead:zeroObserved.has(id),changedAndRestoredRead:zeroRestored.has(id),sampledDigitalDifference:zeroDifferent.has(id)}
}
