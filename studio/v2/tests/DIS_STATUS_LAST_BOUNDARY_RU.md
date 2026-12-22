# STATUS_LAST: граница штатного интерфейса в общем кандидате Studio

**Штатное чтение STATUS_LAST / Lastsignal: BLOCKED_INTERFACE.** Проверен текущий общий кандидат `a8bf99f3a658a8db4351cb829680fd56763cdfbe` (`dot/studio-dis-logger-mixture-integration`). Это ограничение данной интеграции Studio, а не утверждение об отсутствии функции у Bosch 405.

1. **Точное место отсутствия имени.** [Dme31WinSession.cs, строки 26–37](https://github.com/artes2233/-motronic-studio/blob/a8bf99f3a658a8db4351cb829680fd56763cdfbe/studio/v2/host/Dme31WinSession.cs#L26-L37): строка **32** создаёт фиксированный массив из восьми имён; **Lastsignal не входит**. На строках 33–35 проверяются источник и единицы именно этих восьми каналов, затем строка 37 передаёт их конструктору стенда. Закреплённый DME31.prg проверяется на строке 26, но сам факт наличия файла не даёт исполняемого PRG-job.
2. **API общего сеанса.** [Studio.cs, строки 84–97](https://github.com/artes2233/-motronic-studio/blob/a8bf99f3a658a8db4351cb829680fd56763cdfbe/studio/v2/host/Studio.cs#L84-L97): `diag/start` создаёт только `Dme31WinSession`; строка **95** принимает для открытого run только `state` или `end`. Прикладного вызова STATUS_LAST / load_display нет. [NamedDiagStand.cs, строки 213–217](https://github.com/artes2233/-motronic-studio/blob/a8bf99f3a658a8db4351cb829680fd56763cdfbe/studio/v2/host/NamedDiagStand.cs#L213-L217): обычный опрос на строке 217 берёт только элементы фиксированного порядка, не динамическое имя. [NamedDiagChannels.cs, строки 20–30](https://github.com/artes2233/-motronic-studio/blob/a8bf99f3a658a8db4351cb829680fd56763cdfbe/studio/v2/host/NamedDiagChannels.cs#L20-L30) не регистрирует STATUS_LAST.
3. **Прикладной выход.** Поиск `STATUS_LAST|Lastsignal|load_display` в `studio/v2/editor` и `studio/v2/host` на этом коммите находит только `DisWorkspace.tsx`, `disLocalDiagnostics.ts` и `dme31Jobs.ts`, а не путь в хосте или логгере. [dme31Jobs.ts, строки 34–38](https://github.com/artes2233/-motronic-studio/blob/a8bf99f3a658a8db4351cb829680fd56763cdfbe/studio/v2/editor/src/dme31Jobs.ts#L34-L38) назначает позиции STATUS_LAST источник **MODEL** и показывает отсутствие кадра модели как недоступность. Этот путь не является штатным чтением и не преобразует тормозной момент в диагностические миллисекунды.

Архивный `load_display` из исследовательского Online48 и подтверждение диагностической шкалы exact B25 описаны в [предыдущем аудите](https://github.com/artes2233/-motronic-studio/blob/22e850f5e32d6de81909fc0fc525df433dc7941b/studio/v2/tests/DIS_NATIVE_READONLY_NEXT_RU.md). Они не подключают отдельный клиент к общему текущему run. **Диагностические мс Lastsignal не равны длительности импульса на форсунке.**

## Что должно появиться у штатной библиотеки

Разрешённый **именованный read-only STATUS_LAST** в уже открытом общем B25/7951-сеансе, не отдельный клиент и не произвольный адрес. Результат должен нести идентификатор профиля, тот же run и эпоху, такты подтверждённого окна запроса и полного ответа, значение с диагностической шкалой, затем подтверждённое штатное завершение того же run. [Текущий View, строки 61–65](https://github.com/artes2233/-motronic-studio/blob/a8bf99f3a658a8db4351cb829680fd56763cdfbe/studio/v2/host/Dme31WinSession.cs#L61-L65) уже отбрасывает другой run/эпоху, отсутствие причинного порядка и устаревший образец; отсутствие такого job нельзя исправить отображением старой записи или расчёта модели. Поэтому **native PASS не заявляется**.

## Исполняемая проверка пользовательского входа

`tests/dme31_status_last_ui.cjs` открывает реальный HTML Studio на локальном **синтетическом** источнике: штатный интерфейс должен показать разрешённый контроль RPM 840 того же run. Затем STATUS_LAST показывает источник модели и без кадра не исполняется; отдельного запроса не появляется. Управляющее завершение того же синтетического run проверяется, но не считается закрытием настоящего ECU-сеанса. В fixture нет подложного STATUS_LAST. **Фактически: Chromium выдал CONTROL PASS и BOUNDARY PASS; нативный результат STATUS_LAST остаётся BLOCKED_INTERFACE.** Собранный HTML проверенного кандидата: SHA-256 `4dc2ec1660a6352587e8df8f0bb65cff6514c4d5b7694bdad673e328c8d0193b`.

```sh
cd studio/v2
NODE_PATH=./editor/node_modules STUDIO_BROWSER=/path/to/chromium node tests/dme31_status_last_ui.cjs
```

Не менялись исполняемый штатный интерфейс, права, профили, прошивка или worker. Виртуальный Windows worker и физический Бош не запускались.
