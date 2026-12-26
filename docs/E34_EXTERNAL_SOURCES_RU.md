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
