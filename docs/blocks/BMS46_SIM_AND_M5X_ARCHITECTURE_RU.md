# BMS43/46, MS45 и M5.2: следующий этап CPU и аппаратной периферии

Дата: 02.01.2027. База Stage2 `d6a1427cf7ddd7f5aeb30543ab13dafba9edf811`. Изменения ограничены отдельным стендом CPU, не приложением WPF/Host, не прошивками, не транспортом и не EWS. Физический ЭБУ и двигатель не запускались.

## Исполняемый этап BMS46: внутренние SIMCR и SYNCR

[MC68336/376, Motorola/NXP, Appendix D.2.1/D.2.3, стр. D-6–D-8](https://www.nxp.com/docs/en/user-guide/MC68336376UMD.pdf#page=6) — первичная документация регистров SIM. [Раздел 5](https://www.nxp.com/docs/en/user-guide/MC68336376UM05.pdf) — назначение MODCLK, PLL, конфигурация шины, reset. 
Модель `tools/bms_sim_prefix/sim.rs` принимает только документированный supervisor-data WORD цикл, ведёт маски SIMCR/SYNCR, разрешает только одну запись MM с переключением окна 0xFFFA00/0x7FFA00, сохраняет значение запроса SYNCR без ответа о захвате PLL. Входы PCB не подставляются: normal reset `00CF` — явно выбранная штатная конфигурация чипа, а не измерение платы. Резервные/тестовые настройки, невходящие в модель размеры/режимы доступа возвращают отказ. Это ограничение стенда, не утверждение, что вся реальная микросхема сигнализирует bus error при этих операциях. Другие регистры, исключения, память/внешние устройства не добавлены.

Реальный CPU: [mc683xx exact 2ec31fe](https://github.com/charlieh0tel/mc683xx/tree/2ec31feba262c40508bc29c7559ea472b8d299b5), MIT/Apache-2.0, проверена лицензия; Rust 1.99.1. В CI запуск четырёх точных ROM из [зафиксированного публичного исследовательского архива](https://github.com/Bartek0x00/BMS46-Wiki/tree/a23f6f4d5e61ed571b5565bbd89c7487cbf93f81) с SHA до и после; исходные файлы не меняются. Их собственные суммы/экспорт подтверждены предыдущей файловой приёмкой, заводское происхождение физической детали не подтверждено.

| ROM F000 | Инструкции CPU32 | Такты ядра | SIMCR | SYNCR (запрос) | Завершение |
|---|---:|---:|---:|---:|---|
| Q28G | 4 | 39 | 4148 | 7F00 | STOP_BOARD_CLOCK_UNVERIFIED |
| P2AG | 4 | 39 | 4148 | 7F00 | STOP_BOARD_CLOCK_UNVERIFIED |
| P2FG | 4 | 39 | 4148 | 7F00 | STOP_BOARD_CLOCK_UNVERIFIED |
| O2AG | 4 | 39 | 4148 | 7F00 | STOP_BOARD_CLOCK_UNVERIFIED |

[CI 53193200091 — SUCCESS, точный коммит 891892d](https://github.com/artes2233/-motronic-studio/actions/runs/53193200091/job/164723092629): пять unit-тестов (reset, actual word, MM once, отрицательные обращения, clock request != LOCK); четыре ROM по два одинаковых независимых запуска, проверка неизменности ROM в экземпляре ядра и SHA файла до/после. Перед исправлением импорта public API было падение компиляции E0603, не скрыто и не ослаблено. Прежняя граница Q28G была 2 инструкции/18 тактов, до обращения SIM; новая 4/39, PC 0x416, после двух документированных записей. Такты — счётчик ядра, не измеренный CLKOUT ECU.

Для `SYNCR=7F00` в документированной PLL конфигурации X=1, Y=63, W=0 => fsys=4*fref; типичные 4.194 МГц дали бы 16.776 МГц, но это условный расчёт, не частота конкретного блока. Внешняя конфигурация MODCLK, маркировка/частота кварца, PLL, фактические делители и reset straps не проверены; следующая проверка по PCB. Не утверждать, что подтверждены все устройства SIM, что работа ECU достигла двигателя, или что выбран реальный источник датчиков. Автомодель отсутствует в данном прогоне.

## Матрица оставшихся блоков и переиспользуемость ядер

| Блок | Архитектура и свидетельство | Что сейчас доказано | Следующее необходимое |
|---|---|---|---|
| BMS43 BE00 | История разработки говорит о серии 6833x/16 МГц, но точный чип не подтверждён | BMS43 file/catalog definitions only, исходный BE00 отсутствует | Подлинный образ и маркировка MCU/платы, reset-вектор |
| BMS46 F000 | MC68336-кандидат, CPU32, 24-bit external | 4 ROM, 5 тестов, 4 native instructions | Кварц/MODCLK, порт E/F, SIM protection/timers, chip select и карта платы, RAM, CTM4/QADC/TPU/QSM; отдельный engine |
| BMS46 EF00 и другие FF-vector F000 | Совместимый файловый профиль, но нет reset prefix | FILE, CPU blocked by erased vector | Полный исходный boot segment; не переносить его из другого SW |
| BMS46 D100Q21F | Только 32-КиБ partial | 209 Areas/сумма/экспорт | Полный D100 с reset vectors |
| M5.2 667 SW40/34, M44 | [Rustle333/M5.2, exact 771d3a0](https://github.com/Rustle333/M5.2/tree/771d3a02f169a09d5be160cbc56563faf6f9aeec) — исследователь указывает Intel 87C196KN; [DIOLUM M5.2](https://diolum.fr/e36-wiki/e36-ecu/m5-2) согласуется | FILE/MAPS; не подтверждены exact KN reset/board | Полная входная память, подтверждение адресного декодирования/банков 128 КиБ и периферии, квалификация ISA и реальный CPU prefix |
| M5.2 667/668 SW23 | Похожее семейство M44, но маркировка платы SW23/668 отдельно не подтверждена | FILE/MAPS | То же, независимо по exact ROM |
| M5.2 474 SW25/30, M62; M73 | [BMW WDS описание M62](https://wds.psjr.org/en/e38old/zinfo/BER0996FB-001121401.htm) подтверждает семейство, не MCU | FILE/MAPS | Фотографии обеих сторон и модель MCU каждой платы, векторы/карта, не переносить предположение M44 |
| M5.2.1 467 SW38 | Отдельная ветвь аппаратуры | FILE/MAPS 256 КиБ | Точный MCU/ASIC/flash reset-map, аппаратное подтверждение |
| MS45.0 4560BO/BN/BL30/BL00 и MS45.1 4570LO/LN/LM | [MS45 PCB analysis](https://www.ms4x.net/index.php?title=Siemens_MS45_PCB_Components) identifies Motorola MPC555 and AM29BL802CB external flash; [AutoTuner implementation](https://www.autotuner.com/pages/ecu/siemens-ms45-mpc555) confirms MCU, [NXP MPC555 manual](https://www.nxp.com/docs/en/data-sheet/MPC555UM.pdf) architecture | 1024-KiB FILE profiles, not proven complete internal MPC code; no CPU execution | Identify internal 448-KiB memory vs external dump, exact reset configuration/boot source, implement PPC RCPU+USIU and memory decode, QADC/TPU/CAN, then board and engine |
| MS45 4560BM/4570LL/4570LL30 | Family above, exact images not present | NOT_QUALIFIED | Genuine full images and identity; no copy from other SW |

### Open-source audit

- [MAME exact 4590bb9 enhanced c196 component](https://github.com/mamedev/mame/blob/4590bb94121376c49a7a4062f028695a2a6d85d2/src/devices/cpu/mcs96/i8xc196.cpp), BSD-3-Clause, is a real ISA source and register model but [mcs96.cpp](https://github.com/mamedev/mame/blob/4590bb94121376c49a7a4062f028695a2a6d85d2/src/devices/cpu/mcs96/mcs96.cpp) uses 16-bit program address space. Not a qualified 87C196KN+128 KiB ECU board. Existing project MCS96 core can be reused after qualifying reset/address decode/INTERNAL register map; do not simply run other variant's core and claim success.
- [QEMU exact a8576ec CPU models](https://github.com/qemu/qemu/blob/a8576ec53c3204c6335270e7b71270da272bf56a/target/ppc/cpu-models.c): MPC555 alias and generic MPC5xx family declaration are conditional on `TODO_USER_ONLY`. Not a demonstrated functional MPC555 system emulator. [GNU PSIM](https://www.sourceware.org/psim/) and [Unicorn](https://github.com/unicorn-engine/unicorn) are generic PowerPC ISA candidates; require testing exact RCPU instructions/SPR/exception behavior and license check before integration. No complete open-source MS45 board emulator confirmed.
- MPC555 internal flash size 448 KiB is independently documented by [NXP](https://www.nxp.com/products/MPC555); 1 MiB external file alone is not sufficient proof of full processor boot. Reset source is configurable ([manual §10, boot mode](https://www.nxp.com/docs/en/data-sheet/MPC555UM.pdf#page=372)). Do not call external file offset 0x100 the real CPU reset vector without board mapping.
- MS45.0 and MS45.1 have different sensor/board circuits; the source PCB evidence distinguishes additional CAN and wideband components. The older [pazi88 RR XML](https://github.com/pazi88/Siemens_ms45_RR-definitions/blob/d7efaf0920e610880975b96247ef4c4d0ca449e2/RR-definitions/Old%20files/MS45%20ECU%20Definitions%20v0.3.xml) labels a C167 memory model, a metadata field not hardware proof. This field must not select the MS42/MS43 C167 CPU in Motronic Studio.

## Не проверено

Полное исполнение каждого блока, двигатель/трекинг, живой Windows UI/приборы, реальное железо. Эти статусы остаются неизменными. BMS46 новый отдельный probe не подменяет прежний ROM-only baseline и не меняет пользовательские исходники карт или firmware. Перенос в общую ветку — только эти добавленные инструменты и workflow, при сохранении отдельной UI-приёмки.
