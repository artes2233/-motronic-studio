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
