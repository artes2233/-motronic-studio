# Ранний 277 / 1267357982 — отдельный неизменяемый runtime и действительный виртуальный запуск
 
База 438f387d595dc7af6b9bd96c8ca61a7f71d0bda2. Exact runtime tested code 8c4f503c6d2816528227e2877128d5036ae6d86e. [CI 53216217871/job164796148902 SUCCESS](https://github.com/artes2233/-motronic-studio/actions/runs/53216217871/job/164796148902). Это **реальный программный virtual engine** через обычный headless UI API, не toy-файл, не CPU-only prefix. Физический автомобиль, K-Line и заводская авторизация не проверялись.

## Образы и разница раннего/позднего 277

| Образ | Hardware | Software | SHA-256 |
|---|---|---|---|
| [Public 7982 .std](https://github.com/KaraZajac/KAT-Dumps/blob/9f263cf14a41837dfbdfc75c09abdb991d07b742/ecu-files/BMW/318/Bmw318i%200261203277-1267357982.std) | 0261203277 | 1267357982 | d13b0e7bcdae56a0f5c18e19eb80624a32958d0dd4d1de5ad80ea5acd634efd3 |
| [Public 7981 .std](https://github.com/KaraZajac/KAT-Dumps/blob/9f263cf14a41837dfbdfc75c09abdb991d07b742/ecu-files/BMW/316/Bmw%20316i%20E36%200261203276-1267357981(wette).std) | 0261203276 | 1267357981 | 72301f00ce698c4cada0cfe596b417c91c37dc6aff6c468c809a18ebe475c918 |
| Stock archived 276/7914 | 0261203276 | 1267357914 | c02ae83ed77a1f896307edce297d445ae7ae023e96bc4a4da0a0036840e02193 |
| Archived late 277/8592 | 0261203277 | 1267358592 | 31b3e1ecc69f2d3bf84f34e9c116440b125f85a58c51a738f91896edb1c408d6 |

Public .std — общедоступные точные архивные образы, checksum PASS; независимо заводским OEM не сертифицированы. Ни новые private BIN пользователя, ни образ 7981, ранее полученный пользователем из своего файла, здесь не использовались. Все входы 32KiB и SHA проверены до опыта; no modifications.

7982 против public 7981: 3650 отличий, 7 в диапазоне 1F00–1F25, 3643 в 42AE–5F2A. Против 7914: 3761, 20 в 1F00–1FCA, 3741 в 42AE–5FCF. Все 25006 байт вне общих ID/data bounds [1F00,2000), [42AE,6000) совпадают с обоими ранними 276. Это не доказательство всех семантик исключённых полей (четыре байта до прежней calibration window относятся к неизвестным нам прилегающим данным), но сильное доказательство совместимости семейства. Late8592 отличается на 30415 байт всего, 23002 из 25006 вне этих ранних областей. 277 одинаковый hardware number не означает одинаковый runtime.

[ETK replacement chain](https://bmwfans.info/parts-catalog/12141247912) и [следующая деталь 1743247](https://bmwfans.info/parts-catalog/12141743247) связывает BMW 1247851 (7982) с поздним service replacement, но не доказывает одинаковую ASIC/PCB/маску. Физические внутренние фото exact 7982 не найдены, поэтому проверка — функциональная совместимость **точного** образа, а не доказательство сорта физического S702. Старый UI test bench17.cjs использовал toy signatures без программы для общего 276/277, если BENCH17 не передавался; не использован как свидетельство этого запуска.

## Изменение программы

В `Block.cs` сохраняется отдельная identity `m17_277_7982` с **полным exact SHA** и ReferenceOnly=true. Не наследуется некорректный ID 276; явно выбирается существующий early M43B18 model и behavioral worker `m17.inc` с прежними layout/meter/dead/kind. Карты остаются RAW/read-only. Неизвестный/изменённый 277 не падает на широкий layout 276; late8592 остаётся справочно без стенда. `Firmware.ExportFactory()` для ReferenceOnly возвращает точные исходные байты; `VirtualEcu` открывает их в обычном local worker process. Никаких изменений worker, ROM, K-Line, EWS или допусков. Обычные ранние предположения behavioral worker не равны экспериментально измеренной физической авторизации.

## Реальный тест через штатный вход

CI: сборка **фактического существующего** worker (`g++ -o tools/worker12/worker @tools/worker12/sources.txt`), Headless net8.0 и Core net6.0, запуск обычной loopback программы, X-Key, `/api/open` → identity + passport → `/api/ecu/start?coolant=85&baud=0` → реальные `/api/state` frame того же run → обычные pedal 30%/load35 → `/api/ecu/stop`. Не подменять prior loaded profile при неуспешном open. Проверены RPM/AFR/reset and nonempty map use tracking + 256 байт inner RAM as 512 hex characters. Отдельный реальный Chromium UI test подтвердил точный ID, только read-only download, неизменяемый файл, отказ модифицированному 277, RAW header, late8592 bench unavailable.

| Virtual profile | First post-crank model RPM | Idle model / ECU RPM | Idle AFR model | Load model / ECU RPM | Loaded AFR model | Resets |
|---|---:|---:|---:|---:|---:|---:|
| **277/7982 B18** | 1033.32 | 899.23 / 880 | 14.65 | 4630.35 / 4600 | 14.66 | 0 |
| 276/7914 B16 | 1014.39 | 858.49 / 840 | 14.81 | 4519.99 / 4520 | 14.69 | 0 |
| 276/7981 public B16 | 942.27 | 911.03 / 880 | 14.70 | 4517.79 / 4480 | 14.72 | 0 |

Все три реально запустились через API, стабилизировались, ответили на нагрузку, вернули один и тот же controller run с native worker model cells и map use, завершили сеанс. Model RPM не следует выдавать за физические измерения. Read-only exact 7982 не даёт online calibration write. Late 277/8592 API отказывается запускать, unchanged.

## Что переносимо на 660/661 функционально

1. **Переиспользовать:** existing M43B16/B18 engine plant (объём, filling/friction/starter model), узел Session–VirtualEcu команды coolant/pedal/load, scheduler/timing loop, frame/log/map use contract. Это не связано с 32/64KiB различием и не требует gate-level ASIC.
2. **Использовать вариантно:** 661 C535 WDT/CLK/ADC and existing old Shaft harness→CPU capture/T0 (проверенные отдельно), 660 photo-matched CPU-only и S702 physical low-address latch evidence (отдельная модель). Модельные inputs/output routes привязывать к реальным наблюдаемым firmware event, не выдавать model values за native response. 661 documented grouped injector commands не равны раннему 276 single observed route.
3. **Заменить старый board layer:** старый early worker читает ровно 32KiB + mask и раскладывает верхнюю половину; 660/661 full64KiB будут читать **полный** образ через отдельный qualified board mapping, без усечения/подмены. Наследовать старый early default-onIn/ignored external writes нельзя: незадокументированное обычное действие в S702 не становится доказанным от того, что ранний 7982 работает. Реальная первая внешняя операция 660/661 пока strict unavailable. Ограничиться функциональным поведением конкретных подтверждённых обычных I/O, без моделирования всех транзисторов, но не выдавать предположительные replies за реальные.
4. **Не переносить:** предположительные старые входы как доказательство какой-либо авторизации, вмешательство в защиту или режимы связи. Ни одного external security response не генерировали; phys ECU/EWS NOT_TESTED. Для поздних всё ещё требуется ordinary external peripheral behavior/подтверждённые IO; engine start пока NOT_RUN.

Windows full release не запускался. Проверены Linux normal Headless/Chromium и Core .NET6/8 build. 
