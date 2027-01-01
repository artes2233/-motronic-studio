# Интеграция продолжения стендов — 02.01.2027

Строго от Stage2 `d6a1427cf7ddd7f5aeb30543ab13dafba9edf811`, отдельная `dot/ecu-integration-repair-20270102`. Main и старые ветки без изменений. На этапе 4 автономных компонентов исходное число 83 FILE-профиля / 104 runtime ID сохраняется; не число работающих двигателей. Проверялись только новые автономные функции/границы и их прежние регрессии на исходных файлах, без изменения BIN, допуска, защиты либо транспорта.

| Работа | Точная исходная ревизия | Интеграционный тест (точный head на момент запуска) | Подтверждённый результат |
|---|---|---|---|
| [M43 граница шины](M43_LATE_BUS_BOUNDARY_RU.md) | 8c6e54d6d9b665153ad2aef20f59a02f0e176375 | [53193375962](https://github.com/artes2233/-motronic-studio/actions/runs/53193375962), db72d77cc5e42b555a843f7a117ba675bfd175ed | SUCCESS. 5 оригиналов: строгая остановка на первой неизвестной записи 12 инструкций/18 циклов, наблюдение 76/126 при 17 попытках записи. Повтор/ROM unchanged. EWS UNAVAILABLE; engine NOT_RUN. |
| [V12 EML](V12_EML_EXTERNAL_SENSORS_RU.md) | de14418851bebf5950961bb9987aef2cc882093d | [53193379212](https://github.com/artes2233/-motronic-studio/actions/runs/53193379212), 83dee025561c699bf83b24d3aac99af2a609641f | SUCCESS. Номинальная модель M70 PWG/DK двух банков, отдельное измерение/неподтверждённые S70; нативный EML/двигатель NOT_RUN. |
| [MS4x и ME7.2](MS4X_ME72_BOARD_PINS_RU.md) | c91951b11555000da989db85748558444f5c2e9c | [53193381750](https://github.com/artes2233/-motronic-studio/actions/runs/53193381750), b5752abd7a2f6adb301df75e022e0c8b9f714cf5 | SUCCESS. SRAM/регистр/MUX отдельно; C167 CS3 write-only на MS42 и MS43, устройство неизвестно; ME7.2 два образа candidate CPU и четыре erased prefix, reset map unverified. |
| [BMS46 SIM](BMS46_SIM_AND_M5X_ARCHITECTURE_RU.md) | c7632d34bd710b2d7e03522b7dc150240640b704 | [53193461770](https://github.com/artes2233/-motronic-studio/actions/runs/53193461770), dbfc06f1b33a79ed4d865cf5bed7604069652be5 | SUCCESS. Четыре файла F000: 4 native instructions/39 core clocks, SIMCR/SYNCR конфигурация, фактический clock не измерен. Остальная периферия, двигатель не запускались. |

После этих изменений exact head `5b08e89bdcfef5d8cb48fc5c7525576ef86e0ea1`: последние изменения только path-filter целевого MS4x workflow, чтобы другие компоненты не запускали его повторно. Source blobs совпадают с проверенными ветками, тесты не ослаблены. Каждый интеграционный run проверяет собственный набор; различия между head — другие, независимые компоненты и триггеры, а не изменения уже испытанных исходников.

## Windows

Stage1 `66d81c54033414ee8640770c160adadbdad2558e`: [53182747020](https://github.com/artes2233/-motronic-studio/actions/runs/53182747020), x86/Linux/tuning/worker32 SUCCESS; x64 FAIL original injector-opening test 404, остаточная ошибка 0,008668109094077031 превышает 0,008 мс/В. Снимки skipped. Это исторический результат Stage1, не подтверждение full Stage2/repair. Полный Windows пока не запускается: необходима отдельная целевая проверка исправления 404 и последующая общая приёмка без снятия тестов.
