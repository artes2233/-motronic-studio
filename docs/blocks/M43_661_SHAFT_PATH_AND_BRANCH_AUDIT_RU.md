# Аудит старых M43 веток и восстановленный обычный путь CKP/CMP → CPU 661

База `09c3899f4b0c1e85876501d05ae96cbd0d5f75ef`, exact tested code `5345131b31ad2e754ff27d9f5034502f9053e9ea`. [CI 53213187474/job164786549871 SUCCESS](https://github.com/artes2233/-motronic-studio/actions/runs/53213187474/job/164786549871).

## Аудит старых реализаций

Сверены имена и blob SHA всех непосредственных файлов `tools/m43_phase_bench` с базой (48 записей, включая подкаталог). Нет отсутствующих файлов из предыдущих m43 веток. Различающиеся файлы проверены по назначению:

| Ветка | Head | Записей | Не перенесено (по имени) | Изменились SHA |
|---|---|---:|---:|---|
| m43-phase-bench | e4ea45be | 20 | 0 | start_compare.cpp, run_start_compare.py |
| m43-cpu-qualification | 9fff2305 | 24 | 0 | то же + m43_cpu.hpp |
| m43-periphery | 44a698d2 | 28 | 0 | то же + m43_board_periphery.hpp, test_m43_periphery.cpp |
| m43-adc | bccc39df | 34 | 0 | те же 5 |
| m43-oem-start-observer | 8cf582c8 | 23 | 0 | run_start_compare.py |
| m43-bus-boundary | 8c6e54d6 | 38 | 0 | m43_board_periphery.hpp, test_m43_periphery.cpp |
| m43-661-board-analog | 301025d7 | 40 | 0 | 0 |
| m43-661-qualified-cpu | 7ed1b396 | 45 | 0 | qualified_c535.hpp (660 explicit CPU-only позже) |
| m43-661-s510-feedback | d89841cc | 45 | 0 | 0 |
| m43-8051-disasm | 51af87f3 | 43 | 0 | 0 |
| m17-277-identity | 0c742185 | 43 | 0 | 0 |

Содержательные изменения относительно m43-adc: исправлен внешний cam signal 16 вместо 44 (44 return), добавлена fail-closed запись внешнего устройства и поля first read/write, observer status и проверка UNAVAILABLE. ADC model/тест, SRAM chip, SensorEdges, PlantHarness, ObservedOutputs и connector model сохранены. Нет потерянного работающего ASIC runtime, который можно было бы просто перенести. Старый `m17.inc` рабочий для раннего 276/32KiB layout, не для exact full 64KiB late ROM; старые предположительные I/O нельзя переносить как штатные ответы. У пользовательского пассивного опыта `USER_PROBE_REVIEW_RU.md` 660 5 352 415 инструкций за 10s при фиксированных предположительных входах; это сохранено как observer evidence, не native S702 и не старт. Не повторяли этот опыт как новое достижение.

**Найден реальный неперенесённый обычный путь:** `SensorEdges` и `PlantHarness` реально генерировали модельные 60-2/720° cam уровни, но их события не попадали в `QualifiedCpu535`. `Cpu51::crank` уже реализует INT3/CRC capture; старый strict timer01 вообще останавливался на внешнем C/T режиме. Ранее 661 схема физически связала CKP (X1/67) с S700 P1.0/INT3/CC0 и CMP (X1/16; X1/44 return) с S700 P3.4/T0. Восстановлен именно этот путь, без переноса pinout на 660 и без нового выдуманного сигнала.

## Реализация и ограничения

- `qualified_c535.hpp`: explicit 661 model shaft seed на текущем machine cycle (без artificial edge), затем старые `ConnectorEdge` с относительной модельной отметкой времени. Известные 661 oscillator 12MHz, cycle=1 µs; time must match exact boundary within floating rounding tolerance 1e-6 µs, unknown/future/stale/fractional/wrong pin/duplicate/unreleased line rejects. 660/277 не получают этот путь.
- CKP идёт в прежний `Cpu51::crank` только при смене уровня; CRC и IEX3 соответствуют CC0/I3FR. CMP — обычное чтение pin bit P3.4 и внешний T0 sampled falling edge, count на следующем machine cycle. P1.0/P3.4 non-RMW bit read из явно установленного логического уровня, неизвестный источник UNAVAILABLE. Целые port read и прочие pins **не** квалифицированы как физически наблюдаемые.
- Два optional hook в `core51.inc` для pin read и sampled T0; при отсутствии hooks прежняя логика неизменна. Counter T0 modes0/1/2 используют прежнюю timer increment/overflow; GATE, T1 external, split-mode по-прежнему fail closed. [Siemens 80x515 manual, pp.65/87/96/118](https://www.keil.com/dd/docs/datashts/infineon/80x515_um.pdf) определяет sampling/edge selection; machine-cycle adaptation, не subcycle waveform, external gate/reset/VR conditioner/cam phase не доказаны. Граница инструкции совпадает с уже существующей convention CPU.
- `PlantHarness` использован как именованный старый **модельный** источник, explicit nominal model cam angle/width, не заводская калибровка. No physical sensor or actual injector command synthesized. Обычные входы не дают разрешение запуска; неизвестные внешние периферийные операции всё ещё остановка.
 
## Фактическая проверка
 
```sh
g++ -std=c++17 -O2 -fsanitize=undefined -fno-sanitize-recover=all tools/m43_phase_bench/test_qualified_c535_shaft.cpp -o shaft
./shaft M43.BIN firmware/m17/mask.bin
```

Linux CI проверил точные stock 661/661KAT, mask, stock 276/7914 SHA до/после. Реальные результаты:

| Тест | Итог |
|---|---|
| Старый sensor_edges standalone | 60-2, cam/720°, dropout/recovery/chunk independence PASS |
| Old harness → CPU SFR fixture at 200 model RPM, 0.6s | 232 CKP logical edges, **116 CPU CRC captures** с равенством Timer2, 2 CMP logical edges, **1 sampled T0 count** |
| Same CPU model session dropout/recovery, +0.6s +0.6s | CRC unchanged и no new CKP edges during dropout; **116 restored CRC captures** после recovery; cam counter reaches 3 |
| Logical bit reads, T0 modes0/1/2 overflow, delayed sampling, wrong/future/duplicate/released/unknown | PASS |
| Exact stock 661/661KAT strict with prepared model shaft input | Строгий stop до первой generated edge; ни одно новое событие не применилось. Engine NOT_RUN, ROM unchanged |
| Early stock 276/7914 engine test | Start/drive/stop/CKP loss/recovery PASS, resets0 |
| Prior 661 strict / 660 photo-matched CPU contract | PASS, 660 board inputs remain unavailable |

Это не тест реального двигателя и не увеличение периода native 661/660 исполнения. Штатный `Session.Open/StartVirtual` не менялся; нет нового подтверждённого coupled engine runtime. Доказательство очередной XDATA операции и SRAM CE для соответствующего board — отдельное исследование S702, не дублировано. Присланные пользователем файлы не читались/не модифицировались/не публиковались. 
 
