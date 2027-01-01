# Early M17 engine + late M1.7.3 exact CPU worker route

Интеграция от `a1322f4a9fde3388c12c0c1f523e1443e0f4e1c1`. Каталог **99 исходных ID / 120 runtime** не изменён. Ранний exact public 277/7982 — [проверенный read-only виртуальный двигатель](ECU_M17_EARLY277_NEXT_RU.md). Поздние 660/661 — только квалифицированный CPU route, не двигатель.

Из `46104a364b48345ae1b27be7e13e8dd30663dbf0` на прежней базе `438f387d` переносится [точный late worker route](M43_LATE_WORKER_ROUTE_RU.md), проверенный [53217463762](https://github.com/artes2233/-motronic-studio/actions/runs/53217463762) Linux actual CLI + Windows shipped worker build. Файл `worker_12mhz_coupled_m50.cpp` перед переносом сравнен: SHA точного Git blob в обеих базах одинаков. Профили и обычный UI gate не изменены в этом интеграционном шаге.

**Реальный результат источника:** существующий executable теперь распознаёт три exact 64 KiB stock архивных образа по идентичности, не по размеру. QualifiedCpu535 с соответствующей платой, кандидатная mask проверяется, сохраняются обычные внешние неизвестные операции. Нативный CPU до A081: 12 инструкций/18 machine cycles, при этом engine NOT_RUN/source CPU_ONLY, никаких FRAME и синтетических оборотов. Конфликтующий профиль, неверный mask, неподходящий образ отвергаются; обычные RUN_SLOTS/START_ENGINE не допускаются для этого CPU-only route. Старые 276 и 413 routes прошли byte-equivalent baseline regression.

В интеграции заново проверяется:
1. Actual late worker CLI на 660/661/661KAT, exact input SHA, прежний ранний 276/413; Windows shipped response-file build, не полный Windows релиз.
2. Обычный actual Headless/API с новым worker для exact раннего 277/7982, 276/7914 и public 276/7981, Chromium identity/RAW/refusal/byte-exact export.

Поздний 277/8592, 660/661 сохраняют прежние file-only / unavailable engine capabilities. S702 CE1 и физический ordinary peripheral wiring по-прежнему неизвестны. Никакие разрешения запуска, транспорт, BIN и main не изменены. Full Windows CI не запускается; physical vehicle NOT_TESTED. 
