# BMW E34 и другие BMW E-серии · 50 проектов на GitHub

27 декабря 2026 года · Motronic Studio · E34 520i 1991 года, виртуальный M50B25 и Bosch Motronic 3.1 (405, ПО 7951).

| Задача | С чего начать |
|---|---|
| Сравнить схемы E34 разных лет | [Просмотрщик ETM](#p01) и [пример поиска цепей по схеме E32](#p07) |
| Разобраться с M50 без VANOS | [Фотографии разъёма M3.1](#p08), [платы M50NV и M50TU](#p21), [сравнение управления РХХ](#iac) |
| Подобрать замену ДМРВ | [Схема адаптера Rev 1.1](#p25) и [метод проверки поправки по лямбде](#p15) |
| Сохранить кондиционер при переходе на MS43 | [Мост E36–MS43](#p28), [описания XDF 430069](#p19) и [запрос от климата E46](#p29) |
| Проверить расчёты и импорт в Studio | [Пять напряжений для теста форсунок](#injector), [формат CSV RomRaider](#csv) и [3D-модель E34](#p12) |
| Найти диагностику, адаптер или беспроводной логгер | [Справочник E34](E34_EXTERNAL_SOURCES_RU.md) и [таблица SGBD](E34_SGBD_REFERENCE.csv) |

В каталоге объединены три подборки из 20, 16 и 14 проектов. Каждый репозиторий указан один раз. Ссылка с его именем ведёт на главную страницу, ссылки на файлы и каталоги закреплены за просмотренными ревизиями. Применимость к конкретной машине зависит от рынка, даты выпуска, жгута и номера блока. Испытаний на автомобиле не проводилось.

## По разделам

- [Ремонт и обслуживание E34](#service) · 01–06
- [Электросхемы, моторная коса и свап](#wiring) · 07–11
- [Виртуальный двигатель, настройка и логи](#engine) · 12–20
- [Стенд, платы и датчики](#bench) · 21–27
- [Кондиционер, CAN и трансмиссия](#climate) · 28–32
- [Приборки и бортовой компьютер](#cluster) · 33–41
- [Штатные магнитолы и Bluetooth](#radio) · 42–45
- [Салон, механика и 3D-печать](#body) · 46–50
- [Результаты проверок и следующие шаги](#checks)

<a id="service"></a>

## Ремонт и обслуживание E34

<a id="p01"></a>

### 01. Электросхемы BMW и старые ETM в Windows 11

[BimmerDock/ESeriesWiring](https://github.com/BimmerDock/ESeriesWiring) · [Релиз Windows 11 v0.6.0](https://github.com/BimmerDock/ESeriesWiring/releases/tag/v0.6.0)

Два документа рядом, закладки и заметки. Читает собственные WDS, ISTA и старые североамериканские ETM в PDF. В [списке кузовов](https://github.com/BimmerDock/ESeriesWiring/blob/c5983d53760381c6cacf8f302473e05d4da3f6b4355b6532e4ab3cc22d3228a2/ESeriesWiring.Core/Manuals/ManualModels.cs) есть E34. Проверили выражение из [кода импорта](https://github.com/BimmerDock/ESeriesWiring/blob/c5983d53760381c6cacf8f302473e05d4da3f6b4355b6532e4ab3cc22d3228a2/ESeriesWiring.Core/Manuals/ManualSource.cs) на имени `e34_91` без расширения. Оно распознаёт кузов 34 и год 91.

Для сравнения доступны [ETM 1991](https://www.armchair.mb.ca/~dave/BMW/e34/e34_91.pdf) для 525i, 535i и M5 и [ETM с 520i 1994 года](https://download.bmwland.ru/valera/ETM/bmw_e34_520_low_ETM/E34.pdf). Для сравнения диагностического разъёма см. D100 в первом и 0670.5 во втором. Схема именно 520i 1991 года остаётся открытым вопросом. Переименование PDF не решает различия в проводке.

<a id="p02"></a>

### 02. Инструкции по ремонту и моменты затяжки

[BimmerDock/ESeriesRepair](https://github.com/BimmerDock/ESeriesRepair) · [Релиз Windows 11 v0.3.0](https://github.com/BimmerDock/ESeriesRepair/releases/tag/v0.3.0)

Собирает инструкции, моменты затяжки и специнструмент на одном листе для печати. Поиск по номеру работы или VIN, с дополнительно подключённым старым TIS доступен поиск по симптомам. Нужна своя ISTA. [Список моделей](https://github.com/BimmerDock/ESeriesRepair/blob/9dd0bc4aae85a81e5468843b7ae4a74cbad666987a9ae3aa8edccd308f19321b/ESeriesRepair.Core/Library/KnownCars.cs) не гарантирует наличие конкретной операции для 520i.

<a id="p03"></a>

### 03. Электронный каталог деталей ETK

[emdzej/etkx](https://github.com/emdzej/etkx) · Каталог деталей с иллюстрациями. Для поиска номера разъёма, крепежа или детали по узлу. Требуется своя база ETK в SQLite либо перенос из Transbase. [Исходник импорта](https://github.com/emdzej/etkx/blob/3d6b6f71b84c684353011a95ddc76887f6b058da/scripts/ImportSqlite.java).

<a id="p04"></a>

### 04. Поиск по старой базе TIS

[emdzej/tisx](https://github.com/emdzej/tisx) · Поиск по ремонтным документам TIS с фильтрацией по модели и двигателю. Полезен при наличии старой базы Access. [Скрипт извлечения данных](https://github.com/emdzej/tisx/blob/c6688a88bce1e6d353fe1862d40d9fe2689f75a3/scripts/extract-data.sh) для локального поиска.

<a id="p05"></a>

### 05. Журнал обслуживания E34 520i 1991

[davigali88-netizen/e34-service-book](https://github.com/davigali88-netizen/e34-service-book) · [app.js](https://github.com/davigali88-netizen/e34-service-book/blob/575710c07ffdf39b987fc3d7a1be32bfd1b4944b/app.js) · `575710c0`

В app.js прямо задана исходная машина 520i 1991 года с M50B20. Есть история обслуживания, напоминания и локальное хранение в браузере.

Интерфейс на испанском и английском. При смене браузера нужно учитывать локальное хранение записей.

<a id="p06"></a>

### 06. Каталог колёс и вылеты дисков E34

[th3cavalry/bmwstylewheels.com](https://github.com/th3cavalry/bmwstylewheels.com) · Архив каталога колёс. Из [wheels.json](https://github.com/th3cavalry/bmwstylewheels.com/blob/6464c8bcbb8962045f520df9096de1b489aedbc3/wheels.json) отобраны строки по точному значению `chassis = 5er E34`. В 39 строках нашлось 16 стилей. Для E39 отдельная выборка дала 53 строки и 25 стилей.

| Размер из файла | Вылет | Номера стилей E34 без повторов внутри строки |
|---|---|---|
| `7x15` | ET 20 | 2, 3, 4, 5, 10, 14, 18, 29, 32 |
| `7,5x16` | ET 20 | 5 |
| `390x180TD` | ET 19 | 7 |
| `8x17` | ET 20 | 10, 14, 16, 18, 19, 20, 26 |
| `9x17` | ET 22 | 10, 14, 16, 18, 19, 20, 26 |
| `7x16` | ET 20 | 16, 18, 29 |
| `8x17 *` | ET 20 | 21 |
| `9x17 *` | ET 22 | 21 |
| `9x18` | ET 22 | 37 |
| `8x18` | ET 20 | 37 |

Звёздочка и метрический размер сохранены как в источнике. Это указатель для поиска, применяемость конкретного диска нужно сверять по маркировке и каталожному номеру. Один стиль бывает в разных размерах.

<a id="wiring"></a>

## Электросхемы, моторная коса и свап

<a id="p07"></a>

### 07. Интерактивная электросхема E32

[egor0v/e32-wiring-graph](https://github.com/egor0v/e32-wiring-graph) · [data/e32_90/netlist/6200-01.json](https://github.com/egor0v/e32-wiring-graph/blob/a989be9c4fa3fed7083b4bd21210cb74e736fc49/data/e32_90/netlist/6200-01.json) · `a989be9c`

В каталоге E32 1990 года найдено 218 JSON-файлов схем. Есть просмотрщик, поиск соединений и привязка к странице ETM. Открытый пример ведёт к индикаторам приборки.

Страница 6200-01 помечена auto-vlm-seed. Для E34 нужны собственный ETM и проверка по скану. Исходные PDF в проект не включены.

<a id="p08"></a>

### 08. M50 без VANOS и Bosch M3.1

[whackpak/e36-bosch-motronic-M3.1-M50-NV-Non-VANOS-](https://github.com/whackpak/e36-bosch-motronic-M3.1-M50-NV-Non-VANOS-) · [Состав архива](https://github.com/whackpak/e36-bosch-motronic-M3.1-M50-NV-Non-VANOS-/tree/153bc857f5e56abca52600a98c340ba01ac56e3a) · `153bc857`

Фото 88-контактного разъёма, материалы по питанию и массе E36 1991–1993 годов, отдельная серия фотографий блока 402.

Состав проверен по дереву файлов. Подписи цветов на нидерландском. Совпадение проводки 402 с 405 на E34 не установлено.

<a id="p09"></a>

### 09. Проектирование моторной косы M50B25

[Dams-66/M50-faisceaux-](https://github.com/Dams-66/M50-faisceaux-) · [docs/brochage_ecu.csv](https://github.com/Dams-66/M50-faisceaux-/blob/43c43b15c99769068f4785ab51d8ee33854191ec/docs/brochage_ecu.csv) · `43c43b15`

Из описания жгута формируются таблица контактов, список нарезки проводов, спецификация и HTML. Удобный образец документации для своего свапа.

Донор — турбо M50B25 VANOS в E36 с MaxxECU Race. Распиновку Bosch нужно составлять отдельно.

<a id="p10"></a>

### 10. Редактор жгутов для Windows

[twisted-builds-llc/Twisted_Builds_Harness_Designer](https://github.com/twisted-builds-llc/Twisted_Builds_Harness_Designer) · Редактор автомобильных жгутов для Windows 10/11. При свапе пригодятся чертёж, перечень компонентов и экспорт PDF. [Пример готового чертежа](https://github.com/twisted-builds-llc/Twisted_Builds_Harness_Designer/blob/29a4e67ae7d142607e528ac7b1a457d87e1ce64d/example_harness/S10_harness_design.pdf) показывает формат. Штатной схемы E34 в примере нет.

<a id="p11"></a>

### 11. Проводка M54B30 и Motronic 1.3

[gusew-wl/motronic-m54b30](https://github.com/gusew-wl/motronic-m54b30) · Русскоязычные [заметки по проводке](https://github.com/gusew-wl/motronic-m54b30/blob/d49b6a54635b5d289f55e7c9b0d6298f7bd64bde/wire.md) для M54B30. В проекте есть X60003 и работа с Motronic 1.3. Использовать как пример документирования переходника. Распиновку DME 3.1 по этим заметкам подтвердить нельзя.

<a id="engine"></a>

## Виртуальный двигатель, настройка и логи

<a id="p12"></a>

### 12. Трёхмерная модель E34 и симуляция разгона

[RRG314/e34-physics-laboratory](https://github.com/RRG314/e34-physics-laboratory) · [Открыть демонстрацию автора](https://rrg314.github.io/e34-physics-laboratory/)

Учебная модель разгона 525i. Для окна виртуального стенда особенно полезны отдельные [кузов](https://github.com/RRG314/e34-physics-laboratory/blob/cd8fbdc95cdee3dbbe462ef6adfc4c213c31a297/public/models/e34-525i/e34-body.glb) и [колесо](https://github.com/RRG314/e34-physics-laboratory/blob/cd8fbdc95cdee3dbbe462ef6adfc4c213c31a297/public/models/e34-525i/e34-wheel.glb). Можно показывать движение машины по скорости стенда и вращать колёса независимо. У двух моделей [лицензия CC BY 4.0](https://github.com/RRG314/e34-physics-laboratory/blob/cd8fbdc95cdee3dbbe462ef6adfc4c213c31a297/public/models/e34-525i/LICENSE.md). При использовании указать Uralvagonzavod и адаптацию E34 Physics Laboratory, ссылку на лицензию и свои изменения. У кода MIT.

Проверили заголовки GLB и прочитали JSON внутри обоих файлов. Оба glTF 2.0, внешних URI в ресурсах не обнаружил.

| Файл | Байт | Сеток | Материалов | Изображений |
|---|---:|---:|---:|---:|
| e34-body.glb | 1 835 452 | 21 | 3 | 2 |
| e34-wheel.glb | 71 772 | 1 | 1 | 1 |

В [параметрах машины](https://github.com/RRG314/e34-physics-laboratory/blob/cd8fbdc95cdee3dbbe462ef6adfc4c213c31a297/src/data/vehicle.ts) указаны 525i 1995 года, M50B25TU, Getrag 250G и 205/65 R15. Для проекта с DME 405, ZF 310Z и 205/55 R15 переносить эти числа без проверки нельзя. Модели в WPF не проверялись.

<a id="p13"></a>

### 13. Виртуальный M52 на MS41

[Diolum/MS41-Simulator-M52](https://github.com/Diolum/MS41-Simulator-M52) · [docs/Guide_utilisateur/index_en.html](https://github.com/Diolum/MS41-Simulator-M52/blob/fb83a74a3cba9f12995eee944688c49b35793ae2/docs/Guide_utilisateur/index_en.html) · `fb83a74a`

В руководстве описаны запуск своего полного дампа, подсветка прочитанных ячеек RomRaider, осциллограммы, имитация отказов датчиков и замер мощности. Java 8+, в том числе Windows.

Опубликован JAR без исходников. Вспомогательный контроллер эмулируется частично, диагностика его 24 выходов всегда сообщает об отсутствии отказа. Модель подогнана по наполнению.

<a id="p14"></a>

### 14. Определения RomRaider для MS41

[Diolum/Siemens-MS41-definitive-definitions](https://github.com/Diolum/Siemens-MS41-definitive-definitions) · [MS41_Diolum_Definitions.xml](https://github.com/Diolum/Siemens-MS41-definitive-definitions/blob/0beec86007602946f46540415db385168a285084/MS41_Diolum_Definitions.xml) · `0beec860`

В одном XML заявлены десять версий ПО, включая MS41.0 ID41 1429861 и ранний ID41 index 00. Подходит для сравнения названий, осей и выбора версии.

Проверены README и наличие XML размером 14 762 790 байт. Автор отдельно отмечает варианты, проверенные только по коду и образам. На 405 эти определения не переносятся.

<a id="p15"></a>

### 15. Виртуальный расходомер M30B35

[alaa198011/m30-virtual-maf-lambda-calibration](https://github.com/alaa198011/m30-virtual-maf-lambda-calibration) · [src/online_calibration.py](https://github.com/alaa198011/m30-virtual-maf-lambda-calibration/blob/cd04c87d4cb31b3ebe1d32b9daad2ab198c27fb9/src/online_calibration.py) · `cd04c87d`

В Python есть раздельные окна для расчёта поправки по широкополосной лямбде и её последующей проверки. Неудачную поправку можно откатить.

Исследование на модели M30B35. Для M50 полезен способ проверки, перенос коэффициентов не обоснован.

<a id="p16"></a>

### 16. Разбор логов для MS43X

[handmade0octopus/ms43x-ve-auto-tuner](https://github.com/handmade0octopus/ms43x-ve-auto-tuner) · [core/samples.py](https://github.com/handmade0octopus/ms43x-ve-auto-tuner/blob/2eae0190897541dc600e5f0d49ff6db8e79d894d/core/samples.py) · `2eae0190`

CSV и TunerPro XDL, работа с двумя банками и компенсация запаздывания смеси. Код разрывает запись при обратном ходе времени и паузах более двух секунд.

Проект рассчитан на MS43X в режиме MAP. У Studio уже есть обработка пауз в LogTune.cs с порогом 1,7 с. Полезно сравнить пограничные случаи и импорт XDL.

<a id="p17"></a>

### 17. Сравнение заездов MS41

[enimarix/speedTech](https://github.com/enimarix/speedTech) · [diff.ts](https://github.com/enimarix/speedTech/blob/4d300a5726d514420959832b7d3bc40fd875341b/src/diff.ts)

Сравнивает совпадающие режимы оборотов и нагрузки по разным поездкам. Есть декодер Innovate LW2 и девять CSV. Внизу приведена проверка одного файла. Записи относятся к чужому проекту.

<a id="p18"></a>

### 18. Каталог Alpina

[ms4x-net/alpina](https://github.com/ms4x-net/alpina) · [README.md](https://github.com/ms4x-net/alpina/blob/375302d32de43dbd1f1a3e0634e262e7b84ec377/README.md)

Для E36 B3 3.0 в каталоге отмечен файл коробки GS7.11. Образ двигателя Bosch 13 56 676 числится отсутствующим. Для B3 3.2 перечислены две версии MS41.1. Это полезное различие при поиске данных для строкера.

<a id="p19"></a>

### 19. Карты и константы Siemens MS43

[emdzej/ms43-wiki](https://github.com/emdzej/ms43-wiki) · Для будущего MS43 с сохранением кондиционера. В описаниях XDF 430069 найдено 11 позиций для [кондиционера](https://github.com/emdzej/ms43-wiki/blob/aaa1cb20855594ac24f6c693a78a776ee114900c/docs/maps/air-conditioner.md), 46 для [расходомера](https://github.com/emdzej/ms43-wiki/blob/aaa1cb20855594ac24f6c693a78a776ee114900c/docs/maps/airflow-meter.md), 158 для [холостого хода](https://github.com/emdzej/ms43-wiki/blob/aaa1cb20855594ac24f6c693a78a776ee114900c/docs/maps/idle-speed.md) и 91 для [VANOS](https://github.com/emdzej/ms43-wiki/blob/aaa1cb20855594ac24f6c693a78a776ee114900c/docs/maps/vanos.md). В частности, `c_accin_dly_1` описана как задержка отключения компрессора при полной нагрузке. Числа включают константы. Они относятся к версии 430069. Соответствие адресам Motronic 405 не установлено.

<a id="p20"></a>

### 20. Измерение динамики по GPS

[milyges/OpenDyno](https://github.com/milyges/OpenDyno) · GPS-измеритель динамики на u-blox M10N, 4 Гц и Qt 6. В [расчёте](https://github.com/milyges/OpenDyno/blob/72d6bacb90fff3bfcaa70307608bf01facaf4fc1/app/dynorunresult.cpp) можно посмотреть переход от отфильтрованного ускорения к силе и мощности. Проект на стадии альфа. Подтверждения точности измерения мощности двигателя нет.

<a id="bench"></a>

## Стенд, платы и датчики

<a id="p21"></a>

### 21. Платы для M50 без VANOS и M50TU

[pazi88/Speeduino-M5x-PCBs](https://github.com/pazi88/Speeduino-M5x-PCBs) · [Rev 2.2](https://github.com/pazi88/Speeduino-M5x-PCBs/tree/0198ede2f604564d30c515d5bdcfb279372bfc55/m50-m40-m60_Pnp/Rev%202.2)

В одной ревизии лежат две отдельные спецификации компонентов для M50NV и M50TU, схема, расположение компонентов и Gerber. Это альтернативный контроллер Speeduino под 88-контактный разъём. Плата не исполняет прошивку 7951.

<a id="p22"></a>

### 22. Аппаратная часть rusEFI Hellen88BMW

[rusefi/hellen88bmw](https://github.com/rusefi/hellen88bmw) · [hellen88bmw-c-schematic.pdf](https://github.com/rusefi/hellen88bmw/blob/e64f67cbf003ad7b62e33da1ab132a729a20cb4f/boards/hellen88bmw-c/board/hellen88bmw-c-schematic.pdf)

В дереве есть схемы PCB и рамки для ревизий A, B, C и редактируемый проект KiCad. Полезно сравнить входные цепи с проектом pazi88. Совместимость с конкретным жгутом 405 не проверена.

<a id="p23"></a>

### 23. Шестицилиндровый стенд с 88-контактным разъёмом

[Kraemer-24/ardustim-6cyl-kraemerperf](https://github.com/Kraemer-24/ardustim-6cyl-kraemerperf) · [SCHEMA.md](https://github.com/Kraemer-24/ardustim-6cyl-kraemerperf/blob/48ed5ef464c3cca572d34c3079fedebde91a63c6/hardware/SCHEMA.md)

Есть SVG, KiCad, схема и список деталей. Автор прямо указал, что плата не изготовлена, посадочное место разъёма предварительное, прошивка второй версии не написана. Годится для разбора структуры стенда.

<a id="p24"></a>

### 24. Измерение температуры выхлопа по цилиндрам

[pazi88/8Ch-EGT](https://github.com/pazi88/8Ch-EGT) · [8xEGT.ino](https://github.com/pazi88/8Ch-EGT/blob/de30485cff64cec934231dbd80e31af48933030b/Arduino%20code/8xEGT/8xEGT.ino)

Восемь термопар K, MAX31855 и STM32. В прошивке каналы 1–4 и 5–8 разнесены по сообщениям CAN 0x20A и 0x20B. Для шести цилиндров остаётся два резервных входа. Для Studio понадобится отдельный приёмник.

<a id="p25"></a>

### 25. Адаптер расходомера HLM под HFM

[HeinrichG-V12/HFM_Adapter](https://github.com/HeinrichG-V12/HFM_Adapter) · Адаптер старого расходомера HLM под HFM. В [Rev 1.1](https://github.com/HeinrichG-V12/HFM_Adapter/tree/e06182634fc5b200deb1c3e488caabeda3fef1dd/hardware/Rev1.1) есть схема, плата Eagle, перечень компонентов и таблица выводов. STM32G431, два аналоговых входа 0–5 В, два аналоговых выхода и память для таблиц. Автор упоминает BMW M70 и настройку через TunerStudio.

В Rev 1.0 автор отметил перепутанные выводы TLE42764 и TLE4252D. В проверенной ветке исходников прошивки не обнаружено, хотя README говорит о готовой версии 1.0. Для связки Mazda или Toyota с Bosch 405 требуются характеристики обоих расходомеров и проверка преобразования. Готовой калибровки для M50 здесь не установлено.

<a id="p26"></a>

### 26. Стенд форсунок и задержка открытия

[afield0/injector_tester](https://github.com/afield0/injector_tester) · Стенд форсунок с Arduino, KiCad и приложением PySide6. Для модели M50 пригодятся [формат профиля форсунки](https://github.com/afield0/injector_tester/blob/8f9eeb07ff6ebbbe6c8d603df433269dd72f1329/desktop_app/injector_profile.py) и [расчёт задержки открытия по напряжению](https://github.com/afield0/injector_tester/blob/8f9eeb07ff6ebbbe6c8d603df433269dd72f1329/desktop_app/advanced_testing.py). Семь штатных тестов прошли. Отдельная проверка выявила лишнее предупреждение на обеих границах диапазона. См. [результаты теста](#injector).

<a id="p27"></a>

### 27. Генератор импульсов спидометра

[jmsmuy/BMWSpeedoPulseGerator](https://github.com/jmsmuy/BMWSpeedoPulseGerator) · [Генератор импульсов спидометра](https://github.com/jmsmuy/BMWSpeedoPulseGerator/blob/5aa9ead30581e618001aeb5149aab963b58f1c49/SpeedoGeneratorBMW.ino) на Arduino. В исходнике заложены 205/55 R16 и 9 зубьев. В начальном расчёте при нулевой скорости получается деление на ноль, а обработчик принимает только положительную скорость. Сначала нужно исправить обработку остановки и проверить параметры конкретной приборки E34.

<a id="climate"></a>

## Кондиционер, CAN и трансмиссия

<a id="p28"></a>

### 28. Кондиционер после перехода на MS43

[ffrizzo/e36-can](https://github.com/ffrizzo/e36-can) · [src/main.cpp](https://github.com/ffrizzo/e36-can/blob/c458ef57581042bf6c05d6e39622bf9137274eb7/src/main.cpp) · `c458ef57`

Исходник для STM32 формирует сообщения приборки E46/E39 для MS43 при сохранении управления кондиционером E36. Имеется обработка реле давления.

Ветка аналогового давления оставлена незавершённой, наружная температура фиксирована. Совместимость с климатом и защитами E34 не проверена.

<a id="p29"></a>

### 29. Пример распознавания запроса кондиционера E46

[yod527/e46-can-bus-aircon-switch](https://github.com/yod527/e46-can-bus-aircon-switch) · [e46_v8_ac.ino](https://github.com/yod527/e46-can-bus-aircon-switch/blob/b220483db95e260e467fd9cf67bf4b220891f026/e46_v8_ac.ino)

Входом служит CAN от климата E46, выходом — реле. Есть корпус STL. Автор указывает IHKR и лишь предполагает поддержку IHKA. Для E34 с MS43 направление обмена другое. Использовать только как пример разбора сообщений.

<a id="p30"></a>

### 30. Шлюз для стенда E39 и E46

[Diolum/BMW_gateway_emulator](https://github.com/Diolum/BMW_gateway_emulator) · [BMW_Gateway_Emulator/BMW_Gateway_Emulator.ino](https://github.com/Diolum/BMW_gateway_emulator/blob/fb6c9628e6f7470ad1d42e1729b50d45110bd5df/BMW_Gateway_Emulator/BMW_Gateway_Emulator.ino) · `fb6c9628`

Arduino-скетч использует IbusTrx и DiagTrx для имитации диагностического шлюза при отсутствии приборки.

Заявлен для архитектуры E39/E46. Возможности ADS и KW71 на E34 из этого не следуют.

<a id="p31"></a>

### 31. Расшифровка CAN на E39

[nberlette/bmw-dbc](https://github.com/nberlette/bmw-dbc) · [src/bmw-e39.dbc](https://github.com/nberlette/bmw-dbc/blob/0bf373ead40fdf235c2fa2ffb5be0538509cd421/src/bmw-e39.dbc) · `0bf373ea`

В файле DBC нашлись три описания сообщений DME с идентификаторами 0x316, 0x710 и 0x720. Подходит как небольшой пример для декодера логов.

В этом файле нет сообщений 0x613 и 0x615 из проекта кондиционера. DBC не покрывает всю сеть E39.

<a id="p32"></a>

### 32. Русская документация по ZF 5HP19

[therudywolf/gs860-5hp19](https://github.com/therudywolf/gs860-5hp19) · [06-logging-ds2.md](https://github.com/therudywolf/gs860-5hp19/blob/76c7d97edc258fd75ea9fd8f4857c25c68d68e79/docs/ru/06-logging-ds2.md)

Разбор логирования и работы Bosch GS8.60.0 и GS8.60.4. В дереве есть четыре XDF и скрипты. Для E39 важно сверить маркировку коробки и ЭБУ. К механической 310Z этот проект не относится.

<a id="cluster"></a>

## Приборки и бортовой компьютер

<a id="p33"></a>

### 33. Кодировочная вставка High

[LasDesu/E34dash](https://github.com/LasDesu/E34dash) · [clusterinfo.cpp](https://github.com/LasDesu/E34dash/blob/3e4e28a162fdc9141bf5d48664ad2db8aba31b78/clusterinfo.cpp) · `3e4e28a1`

В исходнике описаны варианты двигателя и характеристики баков, включая 80 л пластик и 81 л сталь. Подходит для сравнения данных синей или коричневой вставки.

Только приборки High E32/E34. Тип приборки автомобиля 1991 года нужно выяснить отдельно.

<a id="p34"></a>

### 34. Разъёмы приборок Low и High

[duraki/bmw_e34_cluster_test_bench-pinout](https://github.com/duraki/bmw_e34_cluster_test_bench-pinout) · [exports/pdf](https://github.com/duraki/bmw_e34_cluster_test_bench-pinout/tree/d91f7d0577ea387836819da75f7b19fabbe31e8d/exports/pdf) · `d91f7d05`

В exports/pdf лежат отдельные листы для Low 1988–1990, High 1989–1990 и синего разъёма 11-контактного LCD.

Для машины 1991 года применимость зависит от ревизии самой платы. Общий диапазон лет из README шире датировок этих листов.

<a id="p35"></a>

### 35. Своя строка на приборке High

[OficjalnyMichalCzyz/bmw-e32-cluster-manager](https://github.com/OficjalnyMichalCzyz/bmw-e32-cluster-manager) · [arduino/arduino.ino](https://github.com/OficjalnyMichalCzyz/bmw-e32-cluster-manager/blob/eff77cf16fea21dd7b84eed4bdc05426e2fcf4e0/arduino/arduino.ino) · `eff77cf1`

PHP-приложение, виртуальный LCD и скетч Arduino. В скетче выделена строка на 16 символов и передача с контрольной суммой. Возможный экран для температуры и смеси.

В приёме строки нет гарантии завершающего нуля перед копированием. Код стоит проверить на коротких сообщениях и обрыве до подключения дисплея.

<a id="p36"></a>

### 36. Бортовой компьютер E34 на ESP32

[vikin72vv-spec/BMW_OBC](https://github.com/vikin72vv-spec/BMW_OBC) · [BMW_OBC/BMW_OBC.ino](https://github.com/vikin72vv-spec/BMW_OBC/blob/bc318d9bce45adb6daec6fb5f027b4c82755531e/BMW_OBC/BMW_OBC.ino) · `bc318d9b`

Скетч считает импульсы скорости и оборотов, выводит напряжение и температуру, строит графики и содержит веб-настройки.

В проверенном BMW_OBC.ino не найден клиент KW71 для 405. Имя подключаемого logo.h также стоит сверить с деревом файлов перед сборкой.

<a id="p37"></a>

### 37. Индикатор передачи для пятиступки

[LOBACU/Gear_display](https://github.com/LOBACU/Gear_display) · [Codes/5_gear_code_.ino](https://github.com/LOBACU/Gear_display/blob/9fff5f1b1808c2156b6ee7fee6b7a5a32e82e31d/Codes/5_gear_code_.ino) · `9fff5f1b`

Arduino Nano, датчики Холла A3144, схема KiCad и PDF. Скетч различает 1–5, в отсутствие активного датчика показывает 0.

Отдельного распознавания задней передачи в скетче нет. Крепление под кулису ZF S5D-310Z не подтверждено.

<a id="p38"></a>

### 38. Восстановление приборки E30

[FabianGmeiner/BMW_E30_SI_Board](https://github.com/FabianGmeiner/BMW_E30_SI_Board) · [KiCad Projects](https://github.com/FabianGmeiner/BMW_E30_SI_Board/tree/98db8b98af4f9d29e61e9add1e4ce9707e18e0b4/KiCad%20Projects) · `98db8b98`

Схемы KiCad, спецификации, файлы держателей светодиодов и фотографии для платы сервисного индикатора.

Основной объект — ранняя плата E30 VDO. Для E34 интересна документация процесса восстановления.

<a id="p39"></a>

### 39. Классическая стрелочная приборка с CAN

[pazi88/E12_CAN_gauges](https://github.com/pazi88/E12_CAN_gauges) · [CAN_gauges.ino](https://github.com/pazi88/E12_CAN_gauges/blob/3365782cc2bc40a2a18714fcc6b87c0f55eeae3e/CAN_gauges/CAN_gauges.ino)

В корпусе E12 применены шаговые моторы X27 и OLED. В исходнике найдены обработчики оборотов, температуры ОЖ и скорости из кадров E39/E46. В папке 3D Models есть STEP и STL. Механика E34 требует отдельной разработки.

<a id="p40"></a>

### 40. Клавиатура OBC18 и три круглых экрана

[pwmurawski/e36-dash](https://github.com/pwmurawski/e36-dash) · [keypad.cpp](https://github.com/pwmurawski/e36-dash/blob/8dc6218e9599f200707bffd88aa000b605f0424e/e36_dash/keypad.cpp)

ESP32-S3, дисплеи ST77916, декодер rusEFI CAN и режим симуляции. В исходнике есть обработка 18 кнопок E36. Подходит для прототипа дополнительного экрана. Поддержка штатного 405 не заявлена.

<a id="p41"></a>

### 41. Шестерни одометра MotoMeter E30

[danifernandezs/BMW_e30_MotorMeterGears](https://github.com/danifernandezs/BMW_e30_MotorMeterGears) · [README.md](https://github.com/danifernandezs/BMW_e30_MotorMeterGears/blob/1610947daf13281c6e83f47f778fc391cb10d625/38x23/README.md)

Модели 12, 38×23 и 44×17 зубьев с исходниками FreeCAD. Комплект предназначен для версии в километрах. Для VDO и других приборок совпадение размеров проверяется отдельно.

<a id="radio"></a>

## Штатные магнитолы и Bluetooth

<a id="p42"></a>

### 42. Bluetooth для BMW Reverse RDS

[NCPlyn/BMW-Reverse-RDS-Bluetooth](https://github.com/NCPlyn/BMW-Reverse-RDS-Bluetooth) · [WithoutDisplay/src/main.cpp](https://github.com/NCPlyn/BMW-Reverse-RDS-Bluetooth/blob/9f57cd3ff6f4a7e4bf5cfeaae9e55c6f69ab03e3/WithoutDisplay/src/main.cpp) · `9f57cd3f`

Фотографии переделки, код ESP32 с A2DP и ЦАП PCM5102. Разбирается использование штатного регулятора громкости.

Донор — магнитола E36 Reverse RDS. Опубликованный вариант WithoutDisplay рассчитан на классический ESP32 и не предусматривает штатный дисплей.

<a id="p43"></a>

### 43. Bluetooth для Becker BMW Bavaria C Professional

[niz93/CDCEMU2000](https://github.com/niz93/CDCEMU2000) · [CDCEMU2000SW.ino](https://github.com/niz93/CDCEMU2000/blob/adef09cc3b3a3273a9f2a07b42676033b50a7fd6/SW/MCU/CDCEMU2000SW/CDCEMU2000SW.ino)

Автор указывает проверку BE1801 с эмуляцией чейнджера BE0980/BE0982. BE0776 указан отдельно как непроверенный. В папке HW есть проект платы и схемы Altium. Сначала сверить шильдик магнитолы.

<a id="p44"></a>

### 44. Переделка Bavaria Digital II

[walinsky/car_stereo](https://github.com/walinsky/car_stereo) · [BMW_Bavaria_Digital_II_Motherboard.kicad_sch](https://github.com/walinsky/car_stereo/blob/925315188e3ad01ca811de407dfdcb9fd6ce4ad5/schematics/BMW_Bavaria_Digital_II_Motherboard.kicad_sch)

Схемы KiCad и код для кнопок и дисплея. Автор описывает Bluetooth, громкую связь и управление треками. Опубликованный display.c использует LCD-адаптер PCF8574. Сохранение штатного LCD не подтверждено.

<a id="p45"></a>

### 45. Декодер M-Bus магнитолы Alpine CM5908

[danmoussa/mbus_probe_CM5908](https://github.com/danmoussa/mbus_probe_CM5908) · Для владельцев штатной Alpine CM5908 от E30. [Декодер PulseView](https://github.com/danmoussa/mbus_probe_CM5908/blob/4674033b032eecc3d75182981d60edc7075f4322/pulseview/alpine_mbus/pd.py) разбирает обмен магнитолы с CD-чейнджером по M-Bus. [Тест автора](https://github.com/danmoussa/mbus_probe_CM5908/blob/4674033b032eecc3d75182981d60edc7075f4322/tools/test_decoder.py) прошёл для обеих полярностей на синтетическом сигнале. Распиновка физического разъёма и совместимость с конкретной магнитолой E34 остаются неподтверждёнными.

<a id="body"></a>

## Салон, механика и 3D-печать

<a id="p46"></a>

### 46. Контроллер люка E34

[pecherskiy-v/BMW-32F030P4](https://github.com/pecherskiy-v/BMW-32F030P4) · [Core/Src/main.c](https://github.com/pecherskiy-v/BMW-32F030P4/blob/7a95a28a4dcc2ea2c563029620e6d77d8594610b/Core/Src/main.c) · `7a95a28a`

STM32, проект CubeMX, драйвер VNH2SP30 и исходники управления мотором с отдельными сценариями закрытия.

Нужна внешняя библиотека привода. Защита от защемления и поведение при отказах не проверялись.

<a id="p47"></a>

### 47. Печатные платы для салона E34

[bj-/PCB_Projects](https://github.com/bj-/PCB_Projects) · [BMW](https://github.com/bj-/PCB_Projects/tree/6e306088db5c7b71c0ab092b2dea5fb7456f9a7c/BMW) · `6e306088`

Altium-проекты плафона салона, освещения багажника Touring и задних фонарей. Можно оценить форму плат и варианты компоновки.

Проверен состав каталога. Платы задней части Touring требуют отдельной проверки для седана.

<a id="p48"></a>

### 48. 3D-печатная деталь для датчика дросселя Bosch

[WasabiMushyPeas/E28-Turbo](https://github.com/WasabiMushyPeas/E28-Turbo) · [E32-M30-735i-535i-TPS-Sensor-0280120406-v7.stl](https://github.com/WasabiMushyPeas/E28-Turbo/blob/f8997dad4dd66da6ae2c07b7633b1c364c29db77/3D-printed-parts/STL/E32-M30-735i-535i-TPS-Sensor-0280120406-v7.stl)

В проекте M30 для E28 есть STL под датчик E32 735i с номером 0 280 120 406. Это деталь для ДПДЗ. Совместимость с дросселем M50 не проверялась.

<a id="p49"></a>

### 49. Переходники E30 и измеритель топлива

[milescook/bmwe30-speeduino](https://github.com/milescook/bmwe30-speeduino) · [fuel-level-nano.ino](https://github.com/milescook/bmwe30-speeduino/blob/fc839a0596cb7642eca38cb88ccdab4839a8765b/arduino/fuel-level-nano/fuel-level-nano.ino)

В дереве есть STL для впуска и разъёма приборки. Скетч Arduino Nano усредняет 32 замера и отдаёт сырое значение и процент топлива. Нужна калибровка под конкретный бак и датчик.

<a id="p50"></a>

### 50. Интерактивная разборка E36

[sandergrz/bmw-e36-disassembly](https://github.com/sandergrz/bmw-e36-disassembly) · [vanos.js](https://github.com/sandergrz/bmw-e36-disassembly/blob/8fc8b4c21964563e08e83f048ff2e9273962ebb3/systems/vanos.js)

На JavaScript показаны 11 систем, среди них VANOS, охлаждение, дифференциал и сцепление. Модели схематические. Можно изучить порядок визуального разбора узла, размеры с этих моделей снимать нельзя.

<a id="checks"></a>

## Результаты проверок и следующие шаги

Проверены деревья файлов всех 50 репозиториев. Ниже собраны результаты разбора чужих материалов и автономных программных тестов. Измерений на Bosch 405 или новых прогонов виртуальной прошивки 7951 в этой подборке нет.

### Электрика и климат

- [E32](#p07). На листе E32 6200-01 обнаружены 26 уникальных узлов и 20 соединений. Оба конца найдены для всех 20. У 17 связей метка high, у 3 — med. Это проверка внутренней связности данных. Правильность схемы по скану не проверялась.
- [Жгут M50](#p09). Таблица контактов MaxxECU содержит 80 строк, 80 уникальных обозначений и по шесть полей на строку. Совместимость с DME 405 не проверялась.
- [Кондиционер](#p28). У ffrizzo и четырёх копий (flowjob1, Bimmer-pol, esokullu, pxdelta) одинаковый Git blob файла src/main.cpp — 7d6704217395. В двух других просмотренных вариантах, pazi88 и Memfispro, обработка аналогового давления также отмечена TODO.

<a id="iac"></a>

### Управление регулятором холостого хода

Сопоставлены [M50NV](https://github.com/pazi88/Speeduino-M5x-PCBs/blob/0198ede2f604564d30c515d5bdcfb279372bfc55/m50-m40-m60_Pnp/Base%20Tunes/202305/BMW_M50NV_PnP.msq) и [M50TU](https://github.com/pazi88/Speeduino-M5x-PCBs/blob/0198ede2f604564d30c515d5bdcfb279372bfc55/m50-m40-m60_Pnp/Base%20Tunes/202305/BMW_M50TU_PnP.msq) из каталога 202305. У обоих профилей совпали режим PWM Open loop, два канала, Reverse, 120 Гц и все десять точек рабочей таблицы iacOLPWMVal.

| Температура ОЖ, °C | −30 | −20 | −10 | −3 | 5 | 15 | 30 | 45 | 71 | 90 |
|---|---|---|---|---|---|---|---|---|---|---|
| Команда ШИМ, % | 63 | 61 | 59 | 57 | 56 | 55 | 52 | 50 | 49 | 49 |

Из таблицы нельзя вывести физическое открытие клапана или обороты штатного 405. Значения 1000, 950 и 900 об/мин относятся к таблице замкнутого контура, который в этих профилях не выбран. Совпадение двух базовых настроек не означает двух независимых измерений.

В [таблице коррекции форсунок](https://github.com/pazi88/Speeduino-M5x-PCBs/blob/0198ede2f604564d30c515d5bdcfb279372bfc55/Injector%20voltage%20corrections.xlsx) нашлось семь листов. Четыре относятся к M52, M52TU и M54B30, ещё три подписаны Bosch 0280158123, DEKA 6900371 и Bosch 0280155968. Отдельного листа M50 нет. Отметка 3,5 бар относится к расходу. Условия измерения всех задержек по этим подписям установить нельзя.

<a id="csv"></a>

### Проверка формата журнала MS41

В [одном CSV RomRaider](https://github.com/enimarix/speedTech/blob/4d300a5726d514420959832b7d3bc40fd875341b/logs/romraiderlog_2GEARPULL3_20260903_231323.csv) проверено 170 строк по 18 числовых полей. Разделителем служит точка с запятой, дробная часть отделена запятой. Время возрастает от 0 до 13 530 мс. Интервалы 76–87 мс, медиана 80 мс. Есть обороты, напряжение и расход ДМРВ, время впрыска, РХХ, температура воздуха и ОЖ, широкополосная смесь. Формат пригоден для проверки импорта. Это сторонний лог MS41 без подтверждения метрологии, к измерениям на 405 он не относится.

<a id="injector"></a>

### Задержка форсунки и декодер магнитолы

Автономные тесты выполнены на Python 3.12. В каталоге [стенда форсунок](#p26) запускалась команда `python -B -m unittest discover -s tests -v`. Затем проверили пять напряжений на условной кривой. Здесь значения задержки подобраны для теста.

```python
from desktop_app.advanced_testing import (
    AdvancedTestInputs, DeadtimePoint, calculate_advanced_test
)
curve = (DeadtimePoint(10, 1.2), DeadtimePoint(14, 0.8))
for v in (9, 10, 12, 14, 15):
    a = calculate_advanced_test(AdvancedTestInputs(v, 5, 336, 1200, 30, curve))
    print(v, a.interpolated_deadtime_ms, a.voltage_was_clamped, a.warnings)
```

| Вход, В | Задержка, мс | Флаг ограничения | Оценка |
|---:|---:|---|---|
| 9 | 1,2 | да | ниже диапазона |
| 10 | 1,2 | да | лишнее предупреждение на первой точке |
| 12 | 1,0 | нет | интерполяция верна |
| 14 | 0,8 | да | лишнее предупреждение на последней точке |
| 15 | 0,8 | да | выше диапазона |

Вычисленные задержки во всех пяти случаях совпали с ожидаемыми. Ветви с `<=` и `>=` помечают точные границы как выход за диапазон. Это стоит учитывать при переносе расчёта.

В проекте [декодера M-Bus](#p45) выполнена команда `python -IB tools/test_decoder.py`. При обеих полярностях декодер распознал 18A и 982, отметил ошибку контрольной суммы 181, выделил помеху 50 мкс и снова распознал 18A.

### Вывод команд

```text
test_conversion_helpers_round_trip (test_advanced_testing.AdvancedTestingCalculationTests.test_conversion_helpers_round_trip) ... ok
test_duty_cycle_at_or_above_one_hundred_percent_blocks (test_advanced_testing.AdvancedTestingCalculationTests.test_duty_cycle_at_or_above_one_hundred_percent_blocks) ... ok
test_nominal_4_stroke_calculation (test_advanced_testing.AdvancedTestingCalculationTests.test_nominal_4_stroke_calculation) ... ok
test_voltage_outside_curve_is_clamped_with_warning (test_advanced_testing.AdvancedTestingCalculationTests.test_voltage_outside_curve_is_clamped_with_warning) ... ok
test_dump_and_load_round_trip (test_injector_profile.InjectorProfileTests.test_dump_and_load_round_trip) ... ok
test_loader_accepts_comments_and_blank_lines (test_injector_profile.InjectorProfileTests.test_loader_accepts_comments_and_blank_lines) ... ok
test_loader_rejects_missing_deadtime (test_injector_profile.InjectorProfileTests.test_loader_rejects_missing_deadtime) ... ok

----------------------------------------------------------------------
Ran 7 tests in 0.001s

OK

inverted polarity: PASS
     18A  radio ping  OK
     982  changer ping OK  OK
     181  radio  CHECKSUM FAIL
     Glitch 50 us
     18A  radio ping  OK
normal   polarity: PASS
     18A  radio ping  OK
     982  changer ping OK  OK
     181  radio  CHECKSUM FAIL
     Glitch 50 us
     18A  radio ping  OK
```

### Что проверить дальше в Motronic Studio

1. **Электрика.** Взять лист ETM по месяцу выпуска и жгуту E34. Вручную сверить маршрут питания 405 от предохранителя до потребителя. Сохранить страницу, разъём, контакт, цвет провода и степень уверенности.
2. **Холодный пуск.** В одном сеансе 7951 сопоставить ШИМ обеих обмоток РХХ, расчётное открытие, расход воздуха и обороты. От ветки виртуального ЭБУ нужен синхронный вывод обеих обмоток.
3. **Впрыск.** Проверить интерполяцию на пяти условных точках из теста выше. Предупреждение должно возникать только за границами таблицы. Для физической калибровки нужны номер форсунки и измеренная кривая задержки от ветки периферии.
