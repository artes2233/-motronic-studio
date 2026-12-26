# BMW E34 · внешние источники для Motronic Studio

Обзор от 27.12.2026. База Studio — [3adac8d](https://github.com/artes2233/-motronic-studio/tree/3adac8d7a6fcde467c1a43d98e7bec837abcc231). Целевой пример — Bosch 0 261 200 405, M3.1, ПО 1 267 357 951, M50B25. Здесь собраны описания проектов и документация. Испытания сторонних устройств и программ на автомобиле не проводились. Сторонний код, прошивки и диагностические базы в этот документ не включены.

Внутри проекта см. [текущее приложение](../studio/app/README_RU.md), [совместимость функций DIS для 405](../studio/v2/DIS_405_COMPATIBILITY_RU.md), [рабочее место DME](../studio/v2/DIS_WORKSPACE_RU.md) и [план проверок по симптомам](../studio/v2/DIS_SYMPTOM_PLAN_RU.md). Документы v2 фиксируют контекст разработки. Состав текущего приложения сверять с [основным README](../README.md).

## ПЗУ и трекинг

| Источник | Что описано | Граница применимости |
|---|---|---|
| [OneRom-Valdas](https://github.com/Fregisz/OneRom-Valdas) | Плагин One ROM для RP2350, TunerPro RT через USB COM, Trace адресов EPROM, BIN/XDF и ADX | В списке испытаний автора только M2.8.1 с 27C512. Для M3.1 с 27C256 требуется отдельное подтверждение. README ограничивает использование личным некоммерческим сценарием. |
| [One ROM](https://github.com/piersfinlayson/one-rom) · [таблица микросхем](https://github.com/piersfinlayson/one-rom/blob/main/docs/CHIP-TYPES.md) | В таблице есть 27C256 и 27C512 | Проверять конкретную плату, вариант микросхемы и время доступа. Поддержка формата ПЗУ сама по себе не подтверждает работу в ЭБУ. |
| [one-rom-ostrich](https://github.com/piersfinlayson/one-rom-ostrich) | Демонстрация USB-протокола Ostrich 2.0 через API плагинов | Неполная реализация. Автор предупреждает, что исходную платформу проектировали для ретрокомпьютеров. |
| [TeensyEprom](https://github.com/dspl1236/TeensyEprom) | Проект эмулятора на Teensy 4.1, DIP28, 27C256/512 и выбор образа | В разработке, ориентирован на Audi Hitachi. Проверка на 405 отсутствует. |
| [emuprom](https://github.com/agkaminski/emuprom) | ATmega8, 27C256 и CH340 для UART | Автор проверил ревизию D с TL866 и FellaPC. Здесь CH340 обслуживает эмулятор ПЗУ, это отдельная задача от K/L-диагностики. |

**Как проверять трекинг.** На стенде с известным образом и разметкой сопоставить диапазоны адресов карты с чтениями, отдельно учитывать код, оси и значения. Зафиксировать версии BIN/XDF, частоту выборки и пропуски. Адрес чтения не определяет веса интерполяции. Обращения к перенесённым в RAM таблицам нельзя восстановить только по обращениям к EPROM. Для виртуального и аппаратного опыта сохранять разные идентификаторы сеансов.

## Диагностика и описания блоков

| Источник | Что можно сверить в Studio | Ограничение |
|---|---|---|
| [BimmerDaten](https://github.com/zer02dev/BimmerDaten) | Задания PRG, аргументы, поля результата и таблицы. Связь между моделью, скриптом INPA и PRG | Нужны доступные локальные данные BMW. Наличие задания в файле не гарантирует ответ блока. |
| [OldBMW · DME 3.1](https://oldbmw.ru/diagnostics/engines/27-kompjuternaja-diagnostika-dvigatelja-m50b20-dme-31-na-bmw-e34.html) | На экране M50B20 нагрузка №93 и время впрыска №114 представлены отдельно, оба в мс | Показан Bosch 400 с ПО 1267356300. Номера строк экрана нельзя принимать за адреса или команды 7951. |
| [OldBMW · Siemens MS40.1](https://oldbmw.ru/diagnostics/engines/26-kompjuternaja-diagnostika-dvigatelja-m50b20-vanos-dme-siemens-ms401-na-bmw-e34.html) | Состав диагностических экранов M50B20TU | Отдельный профиль Siemens. Формулы требуют проверки на конкретном ПО. |
| [OldBMW · ZVM 1](https://oldbmw.ru/diagnostics/zke/75-kompjuternaja-diagnostika-modulja-centralnogo-zamka-zvm-1-na-bmw-e34.html) | Экраны диагностики центрального замка E34 | Уточнить комплектацию, вариант кузовного блока и применимый файл описания. |
| [OldBMW · BC III/IV](https://en.oldbmw.ru/documentation/13-bmw-e32-e34-on-board-computer-bc3-bc4-documentation-fault-codes-pinouts-real-time-data-and-actuator-tests-dis.html) | Коды, сигналы, контакты и страницы DIS для бортового компьютера E32/E34 | Основа справочника «ошибка → сигнал → контакт → проверка». Вариант разъёма сверять с электросхемой машины. |

## Стенд и приборная панель

| Источник | Назначение | Что проверить |
|---|---|---|
| [Ardu-Stim](https://github.com/speeduino/Ardu-Stim) · [формы сигналов](https://github.com/speeduino/Ardu-Stim/blob/master/ardustim/ardustim/wheel_defs.h) | Генератор коленвала и распредвала с вариантами 60-2 | Фаза ДПРВ, положение пропуска зубьев и электрические уровни конкретного M50. |
| [check_emulation](https://github.com/spanDN/check_emulation) | Эмуляция Check Control для приборки E32/E34 | Отдельный стендовый узел. Полноценная диагностика кузова этим не подтверждается. |
| [MSM5265 · разбор приборки](https://github.com/ilondonvad/MSM5265-BMW-E34-howDashWorks) | Сигналы штатного дисплея E34 | Сверить ревизию щитка и драйвер дисплея. |
| [BMW-E34-Dash-LCD](https://github.com/ilondonvad/BMW-E34-Dash-LCD) | Замена дисплея приборки на TFT | Полезно для макета виртуальной панели. Это отдельный источник данных от DME. |

## Блоки E34 в EdiabasX

[Таблица CSV](E34_SGBD_REFERENCE.csv) · [Срез каталога b644de8](https://github.com/emdzej/ediabasx-docs-sgbd/blob/b644de8fbfbb4b207f57794e3c7894dc1dc58627/docs/index.md) · [Актуальный справочник](https://emdzej.github.io/ediabasx-docs-sgbd/)

Взяты все строки этого среза, где встречается `E34` без учёта регистра. Получилось 20 описаний PRG, включая альтернативные исполнения и опции разных лет. Общее имя кузова не доказывает наличие оборудования на конкретной машине. Файлы без упоминания кузова могут тоже подходить.

Для 15 диагностических описаний сверены `IDENT`, `FS_LESEN` и по одному примеру результата с указанием типа в CSV. Пять строк `C_*` выделены как кодирование, примеры для них оставлены пустыми. Колонка `jobs_total` включает служебные и изменяющие состояние задания. Вся таблица имеет статус `documentation_only`. Использовать её как справочник, автоматический опрос по таблице не предусмотрен.

| Блок | Описание и ревизия | Пример задания | Что показывает результат |
|---|---|---|---|
| Приборка Low | [KOMBI34L.prg](https://github.com/emdzej/ediabasx-docs-sgbd/blob/b644de8fbfbb4b207f57794e3c7894dc1dc58627/docs/sgbd/KOMBI34L.md) 2.02 | `FG_NR_LESEN` | Номер кузова |
| Бортовой компьютер IV | [BC_IV.prg](https://github.com/emdzej/ediabasx-docs-sgbd/blob/b644de8fbfbb4b207f57794e3c7894dc1dc58627/docs/sgbd/BC_IV.md) 1.04 | `STATUS_LESEN` | Активность сигнала колеса |
| Климат-автомат | [IHKA.prg](https://github.com/emdzej/ediabasx-docs-sgbd/blob/b644de8fbfbb4b207f57794e3c7894dc1dc58627/docs/sgbd/IHKA.md) 1.07 | `STATUS_LESEN_ANALOG` | Температура испарителя |
| Отопление и кондиционер | [IHKR3.prg](https://github.com/emdzej/ediabasx-docs-sgbd/blob/b644de8fbfbb4b207f57794e3c7894dc1dc58627/docs/sgbd/IHKR3.md) 1.05 | `STATUS_ANALOG` | Напряжение клеммы 30 |
| Парктроник | [PDCE38.prg](https://github.com/emdzej/ediabasx-docs-sgbd/blob/b644de8fbfbb4b207f57794e3c7894dc1dc58627/docs/sgbd/PDCE38.md) 1.11 | `STATUS_AUSSCHWINGZEIT_LESEN` | Время затухания заднего левого датчика |
| Память сиденья | [SM_RD.prg](https://github.com/emdzej/ediabasx-docs-sgbd/blob/b644de8fbfbb4b207f57794e3c7894dc1dc58627/docs/sgbd/SM_RD.md) 1.44 | `STATUS_ANALOG_LESEN` | Положение по высоте |
| Память рулевой колонки | [LSM.prg](https://github.com/emdzej/ediabasx-docs-sgbd/blob/b644de8fbfbb4b207f57794e3c7894dc1dc58627/docs/sgbd/LSM.md) 1.52 | `MODELL_COD_LESEN` | Вариант модели |
| Штатная сигнализация | [DWA4.prg](https://github.com/emdzej/ediabasx-docs-sgbd/blob/b644de8fbfbb4b207f57794e3c7894dc1dc58627/docs/sgbd/DWA4.md) 1.09 | `STATUS_EINGAENGE_LESEN` | Состояние клеммы R |
| Двойной люк E34/2 | [DDSHD.prg](https://github.com/emdzej/ediabasx-docs-sgbd/blob/b644de8fbfbb4b207f57794e3c7894dc1dc58627/docs/sgbd/DDSHD.md) 1.34 | `STATUS_POS_LESEN` | Положение передней секции |
| ABS 5 | [ABS5.prg](https://github.com/emdzej/ediabasx-docs-sgbd/blob/b644de8fbfbb4b207f57794e3c7894dc1dc58627/docs/sgbd/ABS5.md) 2.08 | `STATUS_IO_LESEN` | Скорость переднего левого колеса |
| ASC 5 | [ASC5.prg](https://github.com/emdzej/ediabasx-docs-sgbd/blob/b644de8fbfbb4b207f57794e3c7894dc1dc58627/docs/sgbd/ASC5.md) 2.09 | `STATUS_IO_LESEN` | Скорость переднего левого колеса |
| ABD 5 для E34/16 | [ABD5.prg](https://github.com/emdzej/ediabasx-docs-sgbd/blob/b644de8fbfbb4b207f57794e3c7894dc1dc58627/docs/sgbd/ABD5.md) 2.06 | `STATUS_IO_LESEN` | Скорость переднего левого колеса |
| ABS для E34 M5 | [ABS_UC.prg](https://github.com/emdzej/ediabasx-docs-sgbd/blob/b644de8fbfbb4b207f57794e3c7894dc1dc58627/docs/sgbd/ABS_UC.md) 1.23 | `IDENT` | Идентификатор BB |
| АКПП GS7.32 | [AGS732.prg](https://github.com/emdzej/ediabasx-docs-sgbd/blob/b644de8fbfbb4b207f57794e3c7894dc1dc58627/docs/sgbd/AGS732.md) 1.08 | `STATUS_IO_LESEN` | Обороты турбины |
| АКПП GS9.22 | [AGS922.prg](https://github.com/emdzej/ediabasx-docs-sgbd/blob/b644de8fbfbb4b207f57794e3c7894dc1dc58627/docs/sgbd/AGS922.md) 1.11 | `STATUS_IO_LESEN` | Обороты двигателя |

### Что легко перепутать

- **Приборка и климат.** Для Low есть диагностическое описание KOMBI34L. Файлы C_KMB32 и C_KMB34 относятся к кодированию KMBH и KMBL соответственно. У IHKA и IHKR3 разные имена заданий и полей. Для IHKA предусмотрены температуры салона, испарителя и обоих теплообменников.
- **Парктроник.** Несмотря на имя PDCE38, поле ECU включает E34. Время затухания датчика описано в микросекундах. Это отдельная величина от расстояния до препятствия.
- **Тормоза.** У ABS5 и ASC5 описаны скорости четырёх колёс. ABS_UC помечен для M5, ABD5 — для E34/16. Профиль выбирать только после проверки варианта блока.
- **Центральный замок.** [d_0021.grp](https://github.com/emdzej/ediabasx-docs-sgbd/blob/b644de8fbfbb4b207f57794e3c7894dc1dc58627/docs/sgbd/d_0021.md) перечисляет ZVM1 и ZV36. Результат `VARIANTE` указывает имя варианта. В просмотренном индексе отдельной строки ZVM1.prg нет. [ZV36](https://github.com/emdzej/ediabasx-docs-sgbd/blob/b644de8fbfbb4b207f57794e3c7894dc1dc58627/docs/sgbd/ZV36.md) описан для E36.
- **Двигатели.** [01M3_1](https://github.com/emdzej/ediabasx-docs-sgbd/blob/b644de8fbfbb4b207f57794e3c7894dc1dc58627/docs/sgbd/01M3_1.md) в этом каталоге подписан M43. Подмена им профиля 405/M50 дала бы ложное совпадение. [MS401K20](https://github.com/emdzej/ediabasx-docs-sgbd/blob/b644de8fbfbb4b207f57794e3c7894dc1dc58627/docs/sgbd/MS401K20.md) и [DM331K20](https://github.com/emdzej/ediabasx-docs-sgbd/blob/b644de8fbfbb4b207f57794e3c7894dc1dc58627/docs/sgbd/DM331K20.md) описывают варианты M50 с EWS. В первом есть отдельные поля оборотов и температуры воздуха, во втором — отдельные задания для напряжения ДМРВ и расхода воздуха.

## Кабель, протокол и проверка интерфейса

| Материал | Полезная часть | Ограничение |
|---|---|---|
| [ETM E34 1991](https://www.armchair.mb.ca/~dave/BMW/e34/e34_91.pdf) · [ETM 520i 1994](https://download.bmwland.ru/valera/ETM/bmw_e34_520_low_ETM/E34.pdf) | В первом искать D100, во втором раздел 0670.5 Diagnostic link | Первый том охватывает 525i/535i/M5, второй включает 520i другого года. Для 520i 1991 нужна сверка по дате выпуска, рынку и фактической проводке. |
| [motronic-m17-m42 · kkl_ltest.py](https://github.com/marvin6197/motronic-m17-m42/blob/main/tools/kkl_ltest.py) | Пример проверки реакции линии L на RTS, DTR и BREAK без подключения ЭБУ | Проект M1.7/M42. Программа переключает состояния, фактическую реакцию проверяют измерением. По маркировке FT232 или CH340 нельзя установить, как разведена линия L. |
| [Описание KW71](https://deviltux.thedev.id/notes/kw71-protocol-description/) · [E36Diag](https://github.com/marschak/E36Diag) | Справка по обмену и пример интерфейса для сырых ответов KW71 | Основной вариант M3.1 у E36Diag — Bosch 402. Сверять с отдельным профилем 405. |
| [e36cli](https://github.com/jjshoots/e36cli) · [ds2-protocol](https://github.com/opetany93/ds2-protocol) | Пометки о давности данных, симулятор и раздельная обработка транспорта и кадров | DS2. В библиотеке обработка эха возложена на транспорт. Применимость DS2 к конкретному блоку проверять независимо от типа кабеля. |
| [OpenDS2](https://github.com/ecrawshaw/opends2) · [BimmerScope](https://github.com/TheOnlyLoki/bimmerscope) | Организация опроса модулей и сравнение результатов с EdiabasLib на данных .sim | OpenDS2 описывает испытания на E46. Воспроизведение .sim в BimmerScope пригодно для проверки интерфейса и парсера. |
| [Klemme15](https://github.com/Expos-AI/Klemme15) | Пояснения к ошибкам и история состояния по блокам, включая русскую локализацию | Автор прямо исключает E34 из поддерживаемых автомобилей. Полезен как образец интерфейса. |
| [MSM5265-GET-DATA](https://github.com/ilondonvad/MSM5265-GET-DATA) | Пример декодирования сигналов дисплея щитка | До сравнения показаний сверить ревизию дисплея и схему конкретной приборки. |

## Следующая проверка для Studio

1. В автономном каталоге показать варианты для одного блока, например IHKA и IHKR3. До совпадения идентификации оставить вариант неопределённым. Отдельно хранить источник, ревизию и применимость.
2. На тестовом адаптере проверить ответ с нулевым значением, отсутствующее поле, устаревший ответ и ответ другого блока. Только первый случай должен отобразить ноль. Остальные должны дать статус недоступности. Отдельно проверить, что поле IHKA не появляется при выборе IHKR3.
3. Для каждой физической версии кабеля отдельно зафиксировать плату, положение переключателя, разводку переходника и измеренный способ управления L. До такой проверки совместимость с ADS остаётся неизвестной. Вывод о необходимости перемычки из этих источников сделать нельзя.
