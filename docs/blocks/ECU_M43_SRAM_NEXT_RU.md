# M43 SRAM: интеграция pin-cycle и аудит OEM источников

База `7163f8c02451d995c4a62a7519c7b38989551163`. Каталог **99 исходных ID / 120 runtime** неизменен. SRAM pin-cycle независим от CPU, не восстанавливает неизвестный декодер S702.

| Результат | Исходные данные и проверка |
|---|---|
| [SRAM S703 pin-cycle](M43_661_SRAM_PIN_CYCLE_RU.md) | Exact `b9090251791c30fd63d4a987c2de1d81c3e80196`, [53213851227](https://github.com/artes2233/-motronic-studio/actions/runs/53213851227) SUCCESS. Повторно использует S702AddressLatch и Sram6264; явно заданные observed power/retention, ALE, address, CE1/CE2, OE/WE, остальные драйверы, timings. Только консервативные квалифицированные read/WE-write cycle subsets, неизвестные контакты/история/timing блокируют операцию. CE-controlled write и физическая динамика не квалифицированы. Синтетические интервалы теста не являются паспортом конкретной SRAM. |
| [Документ OEM источников](M43_S702_SRAM_OEM_SOURCE_AUDIT_RU.md) | Exact `ca9fcdc3149ede8249af487b771ec6bf9f1e04c3`, только Markdown. Bosch DE3529494A1 описывает независимое удержание питания памяти и запрет выбора при падении питания CPU, но не подтверждает конкретный S702/661. Harris guide объясняет заказную логику, не даёт truth table B58011. Фактическая CE1/CE2 trace точной 660/661 не найдена. |
| Регрессии прежней обычной периферии | Отдельно повторяются прежние 660/661/661KAT stock CPU и early 276, shaft capture/dropout/recovery; [предшествующая проверка](ECU_M43_BOARD_NEXT_RU.md) содержит границы. |

Нет новых CPU wiring / подключения SRAM chip к execution, не моделируется функция CE1/S702/S550. Нельзя выдавать SRAM model-only за дальнейшие native instructions или работающий двигатель. Не подтверждён штатный UI engine launch для 660/661/277; не трогали разрешение запуска, BIN, main. Full Windows не запускаем. Для аппаратной квалификации требуются документы/пассивные осциллограммы точной ревизии платы и контактов; наличие адресной защёлки и условной модели памяти CE decode не доказывает.

## Приёмка объединённого exact code commit

`339d25025ae97a0bcf08fb64145a135d910da935`: **3/3 targeted CI SUCCESS**:

- [SRAM pin-cycle, latch, ordinary peripheral + strict CPU boundaries 53214075596](https://github.com/artes2233/-motronic-studio/actions/runs/53214075596).
- [660 CPU photo qualification, 661/661KAT and early 276 53214075566](https://github.com/artes2233/-motronic-studio/actions/runs/53214075566).
- [661 old harness to qualified CPU + dropout/recovery and 276 53214075678](https://github.com/artes2233/-motronic-studio/actions/runs/53214075678).

Все 9 изменённых путей сверены: 4 exact source blobs, 3 target workflow branch-list additions, 2 Markdown записи. Этот последующий коммит меняет только отчёт; branch-only SRAM workflow может повториться. Full Windows не запущен. Native late engine NOT_RUN, CE1 и CPU wiring неизвестны.
