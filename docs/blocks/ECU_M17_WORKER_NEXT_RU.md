# Early M17 engine + late M1.7.3 exact CPU worker route

Интеграция от `a1322f4a9fde3388c12c0c1f523e1443e0f4e1c1`. Каталог **99 исходных ID / 120 runtime** не изменён. Ранний exact public 277/7982 — [проверенный read-only виртуальный двигатель](ECU_M17_EARLY277_NEXT_RU.md). Поздние 660/661 — только квалифицированный CPU route, не двигатель.

Из `46104a364b48345ae1b27be7e13e8dd30663dbf0` на прежней базе `438f387d` переносится [точный late worker route](M43_LATE_WORKER_ROUTE_RU.md), проверенный [53217463762](https://github.com/artes2233/-motronic-studio/actions/runs/53217463762) Linux actual CLI + Windows shipped worker build. Файл `worker_12mhz_coupled_m50.cpp` перед переносом сравнен: SHA точного Git blob в обеих базах одинаков. Профили и обычный UI gate не изменены в этом интеграционном шаге.

**Реальный результат источника:** существующий executable теперь распознаёт три exact 64 KiB stock архивных образа по идентичности, не по размеру. QualifiedCpu535 с соответствующей платой, кандидатная mask проверяется, сохраняются обычные внешние неизвестные операции. Нативный CPU до A081: 12 инструкций/18 machine cycles, при этом engine NOT_RUN/source CPU_ONLY, никаких FRAME и синтетических оборотов. Конфликтующий профиль, неверный mask, неподходящий образ отвергаются; обычные RUN_SLOTS/START_ENGINE не допускаются для этого CPU-only route. Старые 276 и 413 routes прошли byte-equivalent baseline regression.

В интеграции заново проверяется:
1. Actual late worker CLI на 660/661/661KAT, exact input SHA, прежний ранний 276/413; Windows shipped response-file build, не полный Windows релиз.
2. Обычный actual Headless/API с новым worker для exact раннего 277/7982, 276/7914 и public 276/7981, Chromium identity/RAW/refusal/byte-exact export.

Поздний 277/8592, 660/661 сохраняют прежние file-only / unavailable engine capabilities. S702 CE1 и физический ordinary peripheral wiring по-прежнему неизвестны. Никакие разрешения запуска, транспорт, BIN и main не изменены. Full Windows CI не запускается; physical vehicle NOT_TESTED. 

## Фактическая приёмка объединённого worker

Начальный интеграционный commit `72dca8c6f475cd08ff14a0f95e98220e78f40fd9`: [late CLI + Windows 53217896459](https://github.com/artes2233/-motronic-studio/actions/runs/53217896459) SUCCESS. Early regression initial run [53217896306](https://github.com/artes2233/-motronic-studio/actions/runs/53217896306) остановился до тестов: sparse-checkout не имел новых header dependencies `tools/m43_phase_bench` и `tools/v12_mcs51_audit`. Исправлены **только две строки списка sparse-checkout**, ни один тест не удалён, исполняемый код не менялся. Exact corrected code/CI commit `c12dfb3084055cfb1eb8ea37384e72acbfd6e727`:

- [53218113835](https://github.com/artes2233/-motronic-studio/actions/runs/53218113835) **SUCCESS**: [Linux actual CLI 164802137069](https://github.com/artes2233/-motronic-studio/actions/runs/53218113835/job/164802137069), [Windows shipped worker build 164802136769](https://github.com/artes2233/-motronic-studio/actions/runs/53218113835/job/164802136769), EXE 2 867 200 bytes. Все три exact 660/661 ROM: 12 instructions/18 cycles, A081, CPU_ONLY, ROM UNCHANGED, ENGINE_NOT_RUN. Старые 276 и 413 byte-equivalent baseline, input SHA unchanged.
- [53218113861/job164802136942](https://github.com/artes2233/-motronic-studio/actions/runs/53218113861/job/164802136942) **SUCCESS**: normal API с merged worker и Chromium identity. Фактические новые выборки из лога:

| Profile | Start model RPM | Idle model / ECU RPM | Idle AFR model | Load model / ECU RPM | Loaded AFR model | Resets |
|---|---:|---:|---:|---:|---:|---:|
| 277/7982 | 986.21 | 918.28 / 880 | 14.58 | 4627.63 / 4600 | 14.63 | 0 |
| 276/7914 | 942.50 | 864.53 / 840 | 14.62 | 4521.12 / 4520 | 14.66 | 0 |
| 276/7981 | 940.86 | 916.80 / 880 | 14.62 | 4520.90 / 4520 | 14.64 | 0 |

Tracking native cells 512 hex chars у всех, exact unchanged download and refusal late/modified 277 подтверждены. **2/2 targeted workflows / 3/3 jobs SUCCESS** на corrected commit. Сверено восемь путей; 4 exact source blobs, два narrow workflows и две Markdown записи. Только dependency checkout добавился к первоначальной интеграции. Этот последующий коммит меняет только отчёт; branch-only late route может повториться. Full Windows application CI не запускался; физический автомобиль не проверен.
