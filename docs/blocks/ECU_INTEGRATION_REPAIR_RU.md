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

## Дополнения каталога и точечные Windows исправления

- M1.1 8 read-only профилей / 10 архивов, [53193945102](https://github.com/artes2233/-motronic-studio/actions/runs/53193945102) и [53193947409](https://github.com/artes2233/-motronic-studio/actions/runs/53193947409) SUCCESS, 91+21=112 runtime. OEM checksum UNAVAILABLE.
- M1.x ещё 7 read-only профилей, source exact `9bcd61912c61d65f7a5b09989a358e311bcd42ce`, [53194901078](https://github.com/artes2233/-motronic-studio/actions/runs/53194901078), [53194901113](https://github.com/artes2233/-motronic-studio/actions/runs/53194901113), [53194901087](https://github.com/artes2233/-motronic-studio/actions/runs/53194901087) SUCCESS. Интеграция 98+21=119 runtime подтверждена четырьмя targeted SUCCESS (см. ниже). [Актуальная матрица](ECU_INTEGRATION_MATRIX_RU.md).
- 404: [53193893401](https://github.com/artes2233/-motronic-studio/actions/runs/53193893401) SUCCESS source, точная коррекция интерполяции оси времени открытия форсунок, исходные четыре виртуальные конфигурации и порог неизменны.
- Res.cs: [53194640548](https://github.com/artes2233/-motronic-studio/actions/runs/53194640548) SUCCESS на .NET6/8 Linux/Windows; процессная блокировка и atomic publication кэша, валидный ресурс не переписывается. На integration повторены 404, Res stress, и Core регрессии, все SUCCESS. Полный Windows на этой ветке пока не запущен.

## Результат интеграционной целевой приёмки

Точная версия исходников `edc172dcac567af41f2b1627c60893436c38da93`:

| Run | Результат |
|---|---|
| [53195094769](https://github.com/artes2233/-motronic-studio/actions/runs/53195094769) M1.x extra | SUCCESS, 7 оригинальных архивов, 137 RAW для 174, прежний 157 не изменён, .NET6/8. |
| [53195094772](https://github.com/artes2233/-motronic-studio/actions/runs/53195094772) M1.1 | SUCCESS, прежние 10 архивов, 8 профилей; OEM sum UNAVAILABLE. |
| [53195094783](https://github.com/artes2233/-motronic-studio/actions/runs/53195094783) union | SUCCESS, 98 source/119 runtime, прежние 91 сохранены. |
| [53195094807](https://github.com/artes2233/-motronic-studio/actions/runs/53195094807) M43 | SUCCESS, новый exact read-only каталог не разрушил прежние тесты. |
| [53194862530](https://github.com/artes2233/-motronic-studio/actions/runs/53194862530) Res | SUCCESS Linux/Windows .NET6/8; ancestor 4e8c6a39, Res.cs и тесты byte-identical в edc172dc. |
| [53194857521](https://github.com/artes2233/-motronic-studio/actions/runs/53194857521) 404 interpolation | SUCCESS Node Linux/Windows и виртуальные тесты Windows; ancestor dc41acaf, Res.cs/analyze.js/тесты байт-в-байт сохранены. Изолированный 404 остаток 0,003, затем 404 −0,002 при четырёх тестах; 413 0,004; 413m3 0,006; 484 −0,002 мс/В. Исходные допуски сохранены. |

Проверены точные SHA всех донорских файлов 98-ID пакета и двух исправлений. Матрица содержит ровно 98 ID, совпадающих с catalog_union_ids.json. Никакие исходные изображения не менялись, новые 15 справочных профилей не имеют разрешения редактирования или live/engine. Полный Windows workflow необходимо выполнить отдельно на итоговой ветке.
