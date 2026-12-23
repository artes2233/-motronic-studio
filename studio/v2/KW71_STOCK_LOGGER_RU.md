# Stock KW71 · read-only StudioHost

Основа: `dot/alpha6-zerocal-protocol`, `8d73aaa` (2026-12-22).
Ничего не слито. Порты/реальный ЭБУ в автоматических проверках не открываются.

## Что подключается

Кнопка **Стоковая прошивка · KW71** → источник **Стоковая прошивка (KW71, только чтение)**.
Основной экспериментальный профиль: **K-only KKL**, CH340 / FT232, 8N1, echo по явному флажку.
Владельцу нужно подтвердить непосредственно перед кнопкой: мотор остановлен/на ХХ, не выше 2000 об/мин.
`SerialPort.BreakState` формирует start + восемь LSB-first битов `0x10` + stop, каждый 200 мс;
для `0x10` это эквивалент 7O1. Точность Windows/USB и электрическая полярность **не проверены на железе**.

Скорость: явная или последовательный поиск `10000 → 9600 → 4800 → 1200` с новым wake и новым портом
на каждую попытку. `10000` — профиль `Online56/replay_logger.py`; остальные — кандидаты, запрошенные
владельцем, не доказанные скорости конкретного 7951. Успех требует `55 00 81`, complement `7E`,
F6 counter=1 и ID `5040021620`. F6 определяет совместимое семейство, **не уникальный Bosch 405 / SHA ROM**.
Плохой ID, эхо, block counter и framing не вызывают автоматического reconnect.
Замер bit period по десяти фронтам 0x55 реализован отдельно с допусками; обычный SerialPort не даёт
эти фронты. Время прихода одного USB-байта не выдаётся за измерение скорости.

**L-line ADS** — второй отображаемый профиль, физическая кнопка пока заблокирована:
нет проверенного соответствия RTS/DTR отдельной L-линии. Общая 5-baud waveform seam тестируется,
как и edge-based detector, но физический ADS адаптер не заявлен реализованным.

## Разрешённый обмен

Порт принадлежит StudioHost. Переиспользован `IKlinePort` из `dot/alpha6-kline-connect` без BOOTWIN.
Новый протокол изолирован в `Kw71Protocol.cs`; произвольного byte-command/address API нет.
- ID: только приветственный F6 (не выдуманная IDENT-команда).
- CMD01 / FE: два байта по фиксированным zero-page адресам CD, D2, AE.
- CMD08 / FB: два байта raw10, фиксированные ADC-селекторы 0, 2, 3, 6, 7, 8.
- CMD07 / FC и CMD09 / FC либо 09: чтение памяти ошибок; пять сырых байтов на запись,
  максимум 16 страниц за ручной запрос. Неполнота отмечается, DTC/статусы не додумываются.
- Complement ACK на каждый байт, кроме terminator 03; block counter 2,3,4,5…254,255.
- Межблочный gap минимум 25 мс; ACK gap 1 мс. Эхо снимается строго, включая echo=payload/ACK значения.
- Поддержание сеанса — следующий разрешённый live-read после 250 мс, не неизвестная keep-alive команда.
- 127 запросов на сеанс (включая DTC): унаследованная защита Online50/56 против недоказанного wrap.
  Примерно 32 с при свободном опросе, затем **ручное** переподключение. Авто-wake на ходу нет.
- 5 с без запроса UI → локальное закрытие порта. Ошибка/timeout/unplug/закрытие окна → dispose;
  текущие показания скрываются, новый сеанс не наследует старые значения.

**Отсутствуют** запись памяти, actuator tests, FS_LOESCHEN, CO_ABGLEICH изменения, UPROG и патч.
CMD03 исключён: первый вызов штатно может подменяться Bosch ID `1350` при rC7.0=0.
Высокие адреса не выдаются за CMD01 RAM (архив показывает блокировку hi != 0);
скорость автомобиля 0842 и digital flags с неподтверждённой native адресацией не публикуются.

## Шкалы и границы доказательств

Источник формул: извлечённый `normal_dme31.json`, исходный **DME31.prg** SHA256
`e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b`.
Сам SGBD не добавлен. Извлечены матрица @40744, T_NTC @43747 (offset decoded-file).
Скалярные формулы и все 1024 точки NTC сохранены в `Kw71Scales.cs` и строгом archive decoder.

| Канал | Запрос | Пересчёт DME31.prg |
|---|---|---|
| Обороты | 01, CD | первый байт × 40, 1/min |
| Сигнал нагрузки | 01, D2 | первый байт × 0.05, мс; **не длительность впрыска и не %** |
| Зажигание | 01, AE | первый байт × -0.75 + 78, Grad KW |
| ДМРВ | 08, selector 0 | raw10 × 0.003175 + 1.899 В |
| ДПДЗ | 08, selector 2 | raw10 × 0.005 В; **не throttle %** |
| Питание | 08, selector 3 | raw10 × 0.017025 В |
| УДК | 08, selector 6 | raw10 × 0.00125 В; **не AFR / wideband lambda** |
| Воздух | 08, selector 7 | T_NTC[raw10], °C |
| ОЖ | 08, selector 8 | T_NTC[raw10], °C |

Это **конвенции отображения**, не калиброванный физический замер и не доказательство проводки датчиков.
ADC 0/1023 остаются raw/display с таким ограничением; flags/running/fuelCut/closedLoop/misfire неизвестны.

Источники протокола: `research/Online50_Exclusive_Factory_Online/dme31.py`,
`research/Online56_ReadOnly_Host_Logger/ads_link.py`, `normal_profile.py`, `read_only_logger.py`.
Архивные ROM/mask-handler результаты: `firmware/7951/DME31_Tables_and_KW71_Verified_7951.zip`
(архивный опыт, не новый прогон). Новый тест запускает существующий
`research/Virtual_ECU_405_Workbench/ecu.cpp` с `studio/windows/v1.3.4/native-source/core58.inc`,
публичными stock `7951.bin` и `mask.bin`: F6 + девять read-only запросов идут через реальный KW71 UART path VM,
а ADC/MUX — синтетические входы. VM init/IdealRx **не проверяет физическую линию/BreakState/эхо USB**.

## Лог и событие

`STOCK_KW71.json`: raw payload, raw integer, value/unit, reception host monotonic ms, sequence,
run, source `STOCK_KW71`, provenance `DME31.prg`, quality `DME31_PRG_DISPLAY_UNCALIBRATED`,
hardware `UNVERIFIED_ON_HARDWARE`. ID и отдельно прочитанные сырые fault pages также экспортируются.
Импорт — существующая зона «Логи». Между разными блоками поля неизвестны: нет carry-forward,
сведения с картой F0FC или модели, интерполяции через пробелы и смешивания с Zero Cal.

На каждый новый свежий блок: `window.CustomEvent('studio:telemetry')`, тот же контракт
`runId,timeMs,clockMs,source,rpm,load,throttle,coolant,running,fuelCut,misfire,closedLoop,narrowbandVolts,o2Integrator,raw,quality`.
`rpm/coolant/narrowbandVolts` заполняются **только в собственном блоке** по DME31.prg; остальные в этот момент null.
Дополнительно передаются key/value/unit/provenance/hardware. Поля load/throttle остаются null:
единицы штатных данных не соответствуют % контракта. Непроверенные флаги не выводятся из RPM.
После 1000 мс блок не публикуется как свежий. UI закрывает порт после сетевой потери через 5 с.
AutoTune не получает выдуманный полный синхронный кадр; работоспособность AutoTune на sparse stock данных не заявлена.

## Приёмка

- C# fake serial: 26 сценариев (echo on/off, fragmented/coalesced RX, keyword/F6/counter/type/end,
  invalid ADC, whitelist, caps, keepalive, DTC, unplug/timeout, baud search, front detector, waveform).
- Existing stock VM: 1 integration, девять каналов; точные ADC raw 117/100/822/360,
  MUX 688→25°C и 256→80°C. Двигатель остановлен: RPM=0, это не проверка RPM под нагрузкой.
- Новый archive parser: 9 сценариев; действующий offline logger: 56 assertions.
- Browser: полный путь product controls на fake HTTP backend: согласие → Connect → два sparse events →
  fault read → save → existing logger import → disconnect → ADS guard.
- Полный `tools/check_host.py` Before/After: PASS offline; `BLOCKED_NATIVE_PROFILE` не снят.
- Exact C# host compile Linux Mono и Windows CI; Windows `Build.cmd test` отдельно в CI.

Следующий шаг: ручной тест **с участием владельца**, проверка электрической полярности KKL,
5-baud timing, фактической скорости, echo, сохранения штатной диагностики и правдоподобия каналов.
До него: `UNVERIFIED_ON_HARDWARE`; никакого объявления «готово на машине».
