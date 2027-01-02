# Следующий этап штатных виртуальных стендов: интеграция 02.01.2027

Отдельная ветка `dot/ecu-native-next-20270102` от точного `5471a635e3f9f530c1b37fd95516eda241d9f726`. Счётчик исходных ID **98**, runtime ID с производными 21 окном **119** остаётся неизменным; это не число запущенных двигателей. Продолжающаяся полная приёмка прежней ветки не изменяется, новый полный Windows workflow этой интеграцией не стартует. Все новые изменения — независимые bounded CPU/board qualification, models и документация. Ни прошивка, ни маска, ни пользовательский Core/UI, ни механизм авторизации не изменены.

## Происхождение исходного кода и фактические исходные проверки

| Компонент | Exact code | Docs-only source HEAD | Исходный CI |
|---|---|---|---|
| [M70 352, M40 520](M70_352_PPI_BOUNDARY_RU.md) | `595c3efc5f2b531ddbcc1840d37a757965380095` | `91c03a77c83f32b73dc65c626c4fdc383c3550d9` | [53196592416 SUCCESS](https://github.com/artes2233/-motronic-studio/actions/runs/53196592416) |
| [MS42/MS43/ME7.2](MS4X_NORMAL_RESET_RU.md) | `b77e31dc58fd1f1469c752cb5bc023f393b75113` | `2e33871661427bf520babe74a8240a407eb02c79` | [53196548983 SUCCESS](https://github.com/artes2233/-motronic-studio/actions/runs/53196548983) |
| [M5.2 667, KN](BOSCH_M52_KN_PREFIX_RU.md) | `afc3f5c8a687223c162f70d4485d6784616c6ce8` | `9d22f739c53a2ae0925866a7c4aa4bc0ddc0d0a0` | [53196604419 SUCCESS](https://github.com/artes2233/-motronic-studio/actions/runs/53196604419) |
| [BMS46](BMS46_BOARD_CLOCK_EVIDENCE_RU.md) | `75c30c392664c4587519b3bc28e2c4616378107c` | `6a4465a3e2350ac01dae67790e023b1913b14149` | [53196434498 SUCCESS](https://github.com/artes2233/-motronic-studio/actions/runs/53196434498) |
| [M43 661](M43_661_PCB_ANALOG_AND_PPI_RU.md) | `d5c3868e3fcf13f9f90d92c9e8dc29ff54586066` | `301025d7b384c5e237c4327f3bf8f99296748e40` | [53196801177 SUCCESS](https://github.com/artes2233/-motronic-studio/actions/runs/53196801177) |
| [MS45.1](SIEMENS_MS45_RSR_CANDIDATE_RU.md) | `cbb1ca122e704e1bd9f0d4651387f818351c1de1` | `1cf6a784da54a4c16cfd1f560a4a44a6191ee104` | [53196974423 SUCCESS](https://github.com/artes2233/-motronic-studio/actions/runs/53196974423) |

Для каждого компонента compare от exact code к docs-only HEAD показал только Markdown; все исполняемые файлы перенесены неизменными по Git blob SHA. В соответствующие целевые workflows добавлена только новая ветка push-trigger; workflow M5.2 уже использует path-trigger. Новые targeted acceptance на объединённом коде проверяются отдельно; исходные CI не засчитываются за приёмку нового commit.

## Фактические границы, не подменять запуск

- **352:** строго 12 инструкций/18 машинных циклов, PC600C→A081; TRACE_ONLY 2372/3768 PC6153→A040, 13 попыток записи без доставки, 0 эффектов. Пары конфигурации совпали с измеренной ранней 175 13/13, позиции только 5/13. Контроль 520: строго 12/18, TRACE_ONLY 2349/3733, 11/13 пар, 13/13 позиций. Совпадение не идентифицирует S702 и не позволяет перенести старый latch в 352; точная маска и плата отсутствуют. EML нативно NOT_RUN.
- **MS42/MS43/ME7.2:** 1024 теста правил reset, 72 условные конфигурации strap / 144 повторных прогона девяти точных входных файлов. Шесть file-qualified MS42 — 28 инструкций до CS3 010000; MS43 — 39 до CS3 080000; две 368125 — 3 до CS0 candidate write 009218; 4 файла ME7.2 с FF до выполнения отклонены (внутренний ROM возможен; не объявлены физически испорченными). Реальные straps и шина платы не доказаны.
- **M5.2:** 3 публичных файла 667 с точной идентификацией и 2/2 калибровочными CRC. EU SW34/40 без предполагаемой reset-области, USA SW23 — 1 инструкция только Kx surrogate. **Exact KN retired=0**, следующий watchdog/SFR и memory map неизвестны; наличие 8-КиБ внутренней OTPROM у 87C196KN подтверждено первичным документом, точное содержимое/отображение для каждой платы не подтверждено. Не выдавать за запуск KN.
- **BMS46:** четыре точных source signatures, номинальные 16 MHz выведены из SCI/SYNCR; это не измерение. MODCLK, SLOCK и точная плата неизвестны, новый CPU-run не выполнялся. Ранее 4 инструкции/39 тактов — прежняя граница, не новый результат. BMS43 отдельно не доказан.
- **M43 661:** коррекция CMP signal X1/16 (44 — возврат), новая карта физических групп команд, модель обычных ADC-цепей от реальной схемы. У всех 276/277/660/661/661 KAT только 2/13 совпадающих стартовых пар старой measured 175 sequence, 18/28 до A011 mismatch. Candidate latch 661 не активирован; SRAM read/write, ADC samples = 0. Старый независимый 276 модельный/CPU контроль сохранён, 277/660/661 двигатель NOT_RUN, реальное штатное разрешение UNAVAILABLE.
- **MS45.1 4570LM00:** строгое default UNKNOWN 30 инструкций до RSR; два явно условных POR/HRESET history 42/42 с одним read и фактическим W1C write RSR, следующий read16 MPIOSMDR недоступен. Сравнительное ядро PPC603 не MPC555, RCW/pinmux/уровни платы не подтверждены. Не объявлять аппаратный запуск.

Во всех новых направлениях **ENGINE_NOT_RUN / PHYSICAL_NOT_RUN**. Модель или CI не заменяют квалификацию реального периферийного устройства. Для следующего этапа нужен конкретный физический материал из соответствующих отчётов. Текущая приёмка не подменяет тесты прежнего рабочего 276, 520 и других старых стендов, а результаты строк карты не увеличивают количество исходных профилей.

## Приёмка объединённого exact code commit

`12f174b9ba29473353be01e58c333c4e709b2976`: **7/7 targeted SUCCESS**. Проверены результаты каждого workflow на этом commit, а не на source branches:

- [M70 352 + 520 comparison 53197268029](https://github.com/artes2233/-motronic-studio/actions/runs/53197268029).
- [MS42/MS43/ME7.2 external reset matrix 53197267920](https://github.com/artes2233/-motronic-studio/actions/runs/53197267920).
- [M5.2 KN bounded surrogate 53197267908](https://github.com/artes2233/-motronic-studio/actions/runs/53197267908).
- [BMS46 clock evidence 53197267905](https://github.com/artes2233/-motronic-studio/actions/runs/53197267905).
- [M43 ordinary periphery + prior control 53197267917](https://github.com/artes2233/-motronic-studio/actions/runs/53197267917).
- [MS45 strict PPC32 external reset 53197267950](https://github.com/artes2233/-motronic-studio/actions/runs/53197267950), [MS45 conditional RSR 53197267892](https://github.com/artes2233/-motronic-studio/actions/runs/53197267892).

27 путей сравнения точной интеграции с базой и все их Git blobs проверены: перенос без изменения исполняемого кода, изменены только target workflow branch lists/документация. Тесты не ослаблены. Полный Windows workflow на новой ветке не запущен. Данный последующий commit меняет только эту документацию; нативный/физический пуск по-прежнему не подтверждён.
