# Motronic Studio — объединённые текущие наработки (02.01.2027)

Ветка `dot/motronic-complete-work-20270102`, проверенная база **33748c18f20d09d7244cd777dc440d4088e7a4ff**. Все предыдущие объединённые этапы входят в ancestry базы. Из оставшихся work branches собраны 15 уникальных путей без конфликтов (общие файлы совпадают по Git blob). Точные code/test blobs сохранены, только узкие workflow получили branch trigger. Документы о прежней приватной входной проверке сохраняют агрегированные факты без идентификаторов файлов; новые приватные BIN не загружаются, существующая история других веток не переписывалась.

## Что в этой ветке

| Этап | Фактическая граница |
|---|---|
| [Единый каталог / матрица](ECU_INTEGRATION_MATRIX_RU.md) | **99 исходных профилей, 120 runtime** с производными окнами; это не 120 работающих двигателей. XDF/RAW/read-only профиль и физический запуск различаются. |
| [Независимый RAW и CPU tools](ECU_NATIVE_TOOLS_RU.md) | Отдельный read-only просмотр произвольного файла, MAME/Ghidra, C515/C535 clock/watchdog; 5/5 предыдущих целевых CI. |
| [Native-next](ECU_NATIVE_NEXT_RU.md) | MS42/43, ME7.2 reset, M5.2 KN, BMS46, MS45.1, M43 и V12: кандидатные CPU/periphery и документальные ограничения; 7/7 предыдущих targeted CI, не полные engines. |
| [M43 квалифицированная CPU/периферия](ECU_M43_NEXT_RU.md) | Opt-in C535 WDT/CLKOUT/ADC, S510 circuit model, точный 277 идентификатор; старый 276 regression. |
| [660/661 board, shaft and ALE](ECU_M43_BOARD_NEXT_RU.md) | 661 model CKP/CMP → CPU fixture, dropout/recovery, ALE address latch; 660 photo-matched ordinary CPU only. |
| [SRAM pin-cycle](ECU_M43_SRAM_NEXT_RU.md) | Отдельная модель наблюдаемых CE/OE/WE/timing + OEM source audit, CE1/S702 decode и actual CPU wiring неизвестны. |
| [Early 277 7982](ECU_M17_EARLY277_NEXT_RU.md) | Реальный read-only virtual behavior through ordinary API, existing worker, tracking/load/stop; 276 controls, late 8592 unavailable. |
| [Late worker route](ECU_M17_WORKER_NEXT_RU.md) | Exact 64 KiB stock 660/661 dispatch в штатном executable, без frame/engine; Linux CLI, Windows worker build, early API regression. |
| [Bounded reset prefix](M43_BOUNDED_RESET_PREFIX_RU.md) | [CI 53219375893](https://github.com/artes2233/-motronic-studio/actions/runs/53219375893): ограниченная ordinary reset диагностика, проверенная 8 KiB mask, неподтверждённый код не исполняется, не engine. |

## Последние добавленные точные результаты

- [Аудит старого all-blocks](M43_OLD_ALL_BLOCKS_AUDIT_RU.md), `22d4cc2ae352a5a7b455ba95b309f3db0dce647b`: старые ранние стенды не содержат готового квалифицированного позднего полного 64 KiB runtime.
- [661 selector и CKP](M43_661_SELECTOR_AND_CKP_RU.md), `0a18b1a7ee60e2e86f544230627418a3df0c7716`, [53220522557](https://github.com/artes2233/-motronic-studio/actions/runs/53220522557): разъёмный model P/N/D и planned shaft edges, строгий 661 останавливается до первого фронта; не новый вход ASIC.
- [661 EGS physical pin route](M43_661_EGS_S702_PIN_ROUTE_RU.md), `e29c2686c0392fed33a76ef45785b54ca29cbab5`, [53221132337](https://github.com/artes2233/-motronic-studio/actions/runs/53221132337): физическая цепь разъём → S702; не определены логика/полярность внутренних данных и конкретный CPU register.
- [Native output observation](M43_NATIVE_OUTPUT_OBSERVATION_RU.md), `9ff7cc967265dadf233d93b3eab229dda940e37e`, [53221624395](https://github.com/artes2233/-motronic-studio/actions/runs/53221624395): на exact ранних 276/277 наблюдались реальные переходы эмулируемых CPU output pins при прокрутке; поздние strict не дошли до прокрутки. Добавка в qualified C535 только test-only observer под compile guard, прежние строки сохранены.
- [Аудит прежней 2M пробы](M43_2M_CYCLE_OUTPUT_AUDIT_RU.md), `50d60c4c67196af379a42611f4aa1ce173922841`: агрегированные счётчики CPU не доказывают измерение импульсов и не доказывают запуск. Документальная версия без private file metadata.

## Что уже действительно работает, а что нет

**Программный виртуальный двигатель:** exact public 277/7982 (read-only separate ID, не 276) и оба ранних контрольных 276/7914, public 276/7981 работают через обычный Headless/UI API, existing worker, tracking и штатный stop. Последняя объединённая проверка на предыдущей ветке [53218113861](https://github.com/artes2233/-motronic-studio/actions/runs/53218113861): 277/7982 start 986.21 model RPM, idle 918.28/880 model/ECU, load 4627.63/4600, AFR 14.63 model, resets 0, tracking. Это не физический двигатель и не подтверждение внешней авторизации.

**Поздние 277/8592, 660/661:** engine NOT_RUN. Exact stock late CPU route 660/661/661KAT — 12 instructions/18 cycles до первого неподтверждённого внешнего устройства. Нет fake frames, нет квалифицированных инжекторных/катушечных команд до этой границы. Отдельные модели P/N/EGS/SRAM/CKP не подставляются в неизвестный S702. Необходим реальный ordinary functional bus contract и проверка сквозного причинного пути.

**Прочие блоки:** MS41/42/43/45 и Bosch/V12 остаются в своих проверенных уровнях каталога/CPU/model; собранные исходники, тесты и документы не объявляют физическую/виртуальную готовность сверх подтверждённых результатов.

## Приёмка и ограничения

В этой новой ветке запускаются пять targeted CI: bounded reset + actual late CLI + Windows worker build, ранний 277/API + Chromium, selector/shaft, EGS route и native output observation. Не изменены реальные firmware/mask, main, security controls, обычные UI допуски или private inputs. Full Windows приложение запускается только отдельной проверкой после узких регрессий. 

## Фактическая приёмка объединённого exact code commit

`5b6a69775890e595a2e0e61319b9246c0a4c5706`: **5/5 целевых workflows, 6/6 jobs SUCCESS**, именно на общей ветке:

- [Selector + CKP 53222918551](https://github.com/artes2233/-motronic-studio/actions/runs/53222918551).
- [EGS route 53222918590](https://github.com/artes2233/-motronic-studio/actions/runs/53222918590).
- [Native output observation 53222918574](https://github.com/artes2233/-motronic-studio/actions/runs/53222918574): независимые ранние CPU transitions при model starter, 2/2 injector and 1 coil complete pulses для каждого из двух контролей; late 660/661 12/18, no port transitions/CKP accepted, NOT_RUN. Не физическая измеренная искра/ток.
- [8KiB/late bounded reset + actual CLI + Windows worker 53222918581](https://github.com/artes2233/-motronic-studio/actions/runs/53222918581): оба jobs success, Windows executable 2 872 320 bytes. Три exact stock late ROM всё ещё A081/CPU_ONLY/NOT_RUN, early 276 and 413 output byte-equivalent, bounded diagnostics no stdin consumption, normal admission unchanged.
- [Early 277 + 276 normal API and Chromium 53222918561](https://github.com/artes2233/-motronic-studio/actions/runs/53222918561): actual new sample 277/7982 start 885.21 model RPM, idle 895.17/880 model/ECU, load 4649.26/4640, AFR 14.75 model loaded, resets0, tracking native 512 hex cells; оба ранних 276 passed, late8592 unavailable, read-only exact export and RAW/refusal verified.

Проверены все 20 изменённых путей: 11 exact source blobs, пять narrow workflow branch-list additions, две Markdown redactions private metadata, две сводные документации. Предыдущие verified code branches входят в ancestry; ни один новый firmware file не перенесён.

После завершения этих narrow CI **единственный полный Motronic Studio app CI запрошен** добавлением имени этой ветки в существующий full workflow. Все full test jobs остаются без изменений; статус не считается PASS, пока не завершится. Этот последующий commit добавляет только trigger и отчёт, не меняет исполняемый код; branch-only bounded reset и EGS могут повторно стартовать как узкие jobs.
