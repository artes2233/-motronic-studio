# M43 660/661: отдельная квалификация обычной шины и датчиков

Интеграция от exact `09c3899f4b0c1e85876501d05ae96cbd0d5f75ef` в отдельной ветке. Каталог **99 исходных ID / 120 runtime** неизменен. Не вводим новый runtime двигателя или новые разрешения.

| Проверка | Исходная приёмка | Реальный результат |
|---|---|---|
| 661 S702 address latch | `7f5599655fc24d7ad067326743bd3220d4611a13`, [53213106534](https://github.com/artes2233/-motronic-studio/actions/runs/53213106534) | Изолированный идеальный захват адреса на наблюдаемом ALE high→low, хранение при data phase, отказ при неизвестном входе. Топология физической схемы 661, не модель ASIC; CE1 SRAM S550/S702 остаётся неизвестным. |
| 661 старый shaft harness → CPU | `5345131b31ad2e754ff27d9f5034502f9053e9ea`, [53213187474](https://github.com/artes2233/-motronic-studio/actions/runs/53213187474), docs HEAD `64903fe6f54a10a79593660b0f2b68537be51f4d` | Старый PlantHarness, model 200 RPM, 0.6s: 232 CKP logical edges, 116 CPU CRC captures, 2 CMP edges/1 T0 count. Отдельно same-session dropout 0.6s без новых captures и recovery 0.6s с 116 captures; cam counter 3. Штатный strict 661/661KAT прекращает выполнение до первой сгенерированной model edge; ENGINE_NOT_RUN. |
| 660/5934 CPU photo proof (предыдущий компонент сохранён) | `5f811f79034b3b5fd3be360fd44dd08d10d3c8be`, [53206924606](https://github.com/artes2233/-motronic-studio/actions/runs/53206924606) | 12 CPU instructions/18 cycles до A081; WDT active/count 11, CLKOUT logical route без доказанной частоты. 661 wiring/ADC/shaft не переносится на 660. |

Повторяются три narrow workflow на общем commit, включая обе exact 661 ROM, stock 660 и старый stock 276/7914 start/drive/stop/CKP recovery. Опциональные CPU hooks берутся из испытанного shaft source; common default сохраняется. Изолированный S702 address latch не соединён с неизвестным реальным ASIC и не выдаёт ответ CPU. Документация: [S702 latch](M43_661_S702_ADDRESS_LATCH_RU.md), [CKP/CMP path и аудит старых веток](M43_661_SHAFT_PATH_AND_BRANCH_AUDIT_RU.md), [660 CPU-only](M43_660_CPU_PHOTO_PROOF_RU.md).

Обычная периферия теперь точнее проверена, но S702 CE1/функция первой XDATA операции A081 не доказана. Для физической платы нужны пассивные измерения и точные схемы/маркировки, особенно 660; model sensor/clock не равны нативному двигателю. Не открывался пользовательский engine UI, его допуски не изменены; не утверждается запуск 660/661/277, EWS не менялся, BIN и main не тронуты. Полный Windows CI не запускается.

## Приёмка объединённого exact code commit

`e3069104ee4b401ae53f4e1aee7685ea743c0ebb`: **3/3 target CI SUCCESS**, на объединённой версии:

- [ALE latch + unchanged strict CPU boundary 53213485637](https://github.com/artes2233/-motronic-studio/actions/runs/53213485637).
- [Old harness → qualified 661 CPU / dropout / recovery / 276 53213485629](https://github.com/artes2233/-motronic-studio/actions/runs/53213485629).
- [660 photo-match, exact 660/661/661KAT and stock 276 53213485617](https://github.com/artes2233/-motronic-studio/actions/runs/53213485617).

Все 12 путей проверены, семь exact source Git blobs, три target workflow с добавлением branch entry и две Markdown записи. Этот следующий коммит меняет только данный отчёт; branch-only ALE workflow может повторно запуститься, full Windows не запущен. S702 CE1 неизвестен, поздние двигатели NOT_RUN.
