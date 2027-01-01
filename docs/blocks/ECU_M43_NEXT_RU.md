# M43: квалифицированный CPU до аппаратной границы и точная идентификация 277

База `2d90e2a466a9da4f4271f6af39a053471cd096e9`. Компоненты объединены без подмены статуса нативного запуска. **99 исходных ID +21 производный runtime = 120 runtime**, за счёт отдельного справочного 277/SW7982; не добавлен ни один рабочий двигатель.

| Направление | Точный проверенный источник | Фактический результат |
|---|---|---|
| C535 квалифицированный CPU | `6aea16b74544408aac3453660c87bdbe6f074be5`, [53205245624](https://github.com/artes2233/-motronic-studio/actions/runs/53205245624), документация `7ed1b3963be5a4ab8a34b09e9bf517737c3e1ae2` | Реальные CPU SFR instructions через opt-in модель watchdog, CLKOUT и квалифицированную ADC-модель. Оригинальные 661 и 661KAT: 12 инструкций/18 machine cycles, WDT active/count 11, CLKOUT логическая модель 1 MHz, 0 ADC samples, остановка A081; engine NOT_RUN. |
| S510 обратная связь | `d89841cc414788d581b26d11c9b5065273a87593`, [53205312029](https://github.com/artes2233/-motronic-studio/actions/runs/53205312029) | Проверенный самостоятельный идеальный схемный компонент, независимые входные ветви, latch/rearm, отсутствие питания и неизвестный вход не создают CPU bit. Реальные электрические пороги и динамика неизвестны; S702 остаётся не квалифицирован. |
| 277 идентичность и read-only профиль | `0c742185382f371509f37d569a1c25cddbb87b7d`, [53205399707](https://github.com/artes2233/-motronic-studio/actions/runs/53205399707) | SW7982 точный публичный архивный SHA, 226/226 структурных сигнатур и известная сумма. SW8592 остаётся прежним справочным профилем. Неизвестный/изменённый 277 не проходит как 276, RAW только read-only, разрешение записи/исполнения/транспорта не появляется. |

Старая модель 276/7914 и timed ADC вновь проходят в C535 workflow. Отдельные компоненты остаются самостоятельными. В общем `core51.inc` лишь две добавленные строки для opt-in SFR filter, прежние строки и default неизменны. Никакие private uploaded firmware не включены, exact публичные файлы проверяются в CI. 

Каталог: прежние 98 JSON descriptors сохранены, добавлен один именованный reference descriptor конструируемый в Core; fixture содержит 99 IDs, compiled check явно требует 120 уникальных runtime ID и отсутствие live capabilities нового 277. Существующие проверки не ослаблены. История и границы: [M43_661_QUALIFIED_CPU_RU.md](M43_661_QUALIFIED_CPU_RU.md), [M43_661_S510_FEEDBACK_RU.md](M43_661_S510_FEEDBACK_RU.md), [M17_277_IDENTITY_RU.md](M17_277_IDENTITY_RU.md). 

Новая ветка запускает narrow tests C535/old 276, S510, 277 identity, RAW и catalog union. Full Windows CI не запускается. Для поздних блоков, как и прежде, остаётся неизвестный внешний аппаратный интерфейс S702. Нативный двигатель поздних блоков и физический автомобиль не подтверждены. 

## Приёмка объединённого exact code commit

`f242cd62ec243a73b82f4bce2e07d6e9f271189b`: **5/5 targeted SUCCESS**, проверены именно на объединённой версии:

- [C535 qualified CPU + old 276 53205732731](https://github.com/artes2233/-motronic-studio/actions/runs/53205732731).
- [S510 component + strict PCB reference 53205732782](https://github.com/artes2233/-motronic-studio/actions/runs/53205732782).
- [277 identity + real Chromium 53205732699](https://github.com/artes2233/-motronic-studio/actions/runs/53205732699).
- [RAW regression 53205732647](https://github.com/artes2233/-motronic-studio/actions/runs/53205732647).
- [Catalog union, original files and exact 99/120 53205732682](https://github.com/artes2233/-motronic-studio/actions/runs/53205732682).

Все 21 изменённых путей проверены после создания коммита: 14 точных blobs, 7 запланированных workflow/docs содержаний; никакой другой файл не перенесён. Следующий коммит обновляет только этот отчёт; код остаётся точным. Branch-only S510 и identity workflows могут повторно стартовать на docs-only коммите. Full Windows workflow не запускается.
