# Early 277/7982: подтверждённый read-only виртуальный двигатель

База `438f387d595dc7af6b9bd96c8ca61a7f71d0bda2`. Каталог **99 исходных ID / 120 runtime** неизменен: уже существующий отдельный точный ранний 277 получил подтверждённую возможность **виртуального read-only двигателя**. Не выдаём это за физический запуск, OEM provenance или поддержку поздних ECU.

Включены:
- [История раннего оборудования и прежних стендов](M17_277_EARLY_HARDWARE_HISTORY_RU.md), источник `05ca89a238b2d53988b5463b5fa59c2de2ff02b1`, документально. Старый historical claim не является независимым сегодняшним тестом.
- [Новая фактическая приёмка 7982](M17_277_7982_STOCK_RUNTIME_RU.md), tested code `8c4f503c6d2816528227e2877128d5036ae6d86e`, [53216217871](https://github.com/artes2233/-motronic-studio/actions/runs/53216217871) SUCCESS, документация `035fd68ff01cdc9b84dad7fef954880f2b6668e1`. Обычный Headless/API, существующий worker, Chromium identity/export/refusal, точные входы SHA. 

| Exact virtual profile | Post-crank model RPM | Idle model / ECU RPM | Load model / ECU RPM | Loaded AFR model | Resets |
|---|---:|---:|---:|---:|---:|
| 277/7982 B18 | 1033.32 | 899.23 / 880 | 4630.35 / 4600 | 14.66 | 0 |
| 276/7914 B16 | 1014.39 | 858.49 / 840 | 4519.99 / 4520 | 14.69 | 0 |
| 276/public 7981 B16 | 942.27 | 911.03 / 880 | 4517.79 / 4480 | 14.72 | 0 |

Есть фактический model→existing worker→один runtime session, tracking и обычная нагрузка, штатный stop. Это поведенческий стенд точного раннего образа; не аппаратно квалифицированная модель платы S702, измеренный физический мотор или EWS-проверка. 277/8592 остаётся read-only справочником без bench; 660/661 поздние engine NOT_RUN, CE1/CPU wiring предыдущего SRAM этапа неизвестны. 

Профиль `m17_277_7982` не допускает изменения калибровок, диагностику, online tune или транспорт, экспорт побайтово неизменный. Exact SHA остаётся обязательным, неверный 277 не получает generic ID 276. Изменены только проверенные profile/test files; worker и BIN, main, авторизация не меняются, private BIN не переносились. В catalog validator изменено только именованное утверждение для 7982: read-only, file-only (нет транспортов), bench true, M17 existing model, no Diag/Tunes, no editable cells; все проверки остальных профилей неизменны. Здесь запускается narrow runtime+Chromium, отдельная identity, RAW и catalog union; full Windows пока не запускается.

## Приёмка объединённого exact code commit

`441b46935e1606a6396cd1f7c1d65c2af60f14dd`: **4/4 targeted CI SUCCESS**.

- [Actual normal API runtime 7982 + both 276 and identity in Chromium, 53216861621/job164798177525](https://github.com/artes2233/-motronic-studio/actions/runs/53216861621/job/164798177525).
- [Independent identity 53216861584](https://github.com/artes2233/-motronic-studio/actions/runs/53216861584).
- [RAW regression 53216861589](https://github.com/artes2233/-motronic-studio/actions/runs/53216861589).
- [Catalog, exact 99/120 and unchanged other profiles 53216861664](https://github.com/artes2233/-motronic-studio/actions/runs/53216861664).

Повтор в интеграции имеет свои фактические model sampling values (не копия предыдущей таблицы):

| Profile | Start model | Idle model / ECU RPM | Idle AFR model | Load model / ECU RPM | Loaded AFR model | Resets |
|---|---:|---:|---:|---:|---:|---:|
| 277/7982 | 986.21 | 911.92 / 880 | 14.52 | 4629.44 / 4600 | 14.64 | 0 |
| 276/7914 | 960.40 | 830.06 / 800 | 15.06 | 4520.89 / 4520 | 14.73 | 0 |
| 276/7981 | 957.11 | 923.67 / 920 | 14.58 | 4515.50 / 4480 | 14.70 | 0 |

Для всех трёх tracking nonempty, native cells 512 hex chars; штатный stop, late 8592 unavailable. Отличия чисел при ином моменте выборки не подменяют факт прохождения. Точная интеграция проверена по 11 путям: 5 source blobs, 4 целевых workflow и 2 Markdown. Этот следующий коммит меняет только данный отчёт; branch-only identity может повторно запуститься. Full Windows не запускался.
