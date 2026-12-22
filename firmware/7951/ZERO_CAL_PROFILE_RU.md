# Zero Cal: воспроизводимость и BOOTWIN core (только модель)

## Версия входов и предел доказательства

Основание — одобренные владельцем файлы `firmware/7951`, опубликованные
в `3e979632e78d3366fbf86ce655222bce2b6c81a1`. SHA берутся из неизменённого
`SHA256SUMS.txt`. Это идентичность файлов, **не аутентификация подключённого ЭБУ**.
Проверки этой реализации не открывают COM, не запускают физический ЭБУ,
80C196 VM, двигатель или native profile. `BLOCKED_NATIVE_PROFILE` сохранён.

Выбран **C#**, потому что основной продукт — Windows Studio v2 и его C#
`StudioHost` должен владеть K-line и записью ECU. `host/BootwinProtocol.cs` —
единственный новый codec/parser/session и протокольная модель; он включается
в обычную сборку `host/*.cs` и тестируется тем же кодом. Python используется
только для офлайн-реконструкции/реестра. Нового Python serial-клиента нет.
Маршрут Connect/UI/COM не включён: это следующий PR, а не скрытый fallback.

## Воспроизводимая реконструкция

Из любого рабочего каталога:

```sh
python3.12 -B /path/to/repo/research/7951_BOOTWIN_ZERO_CAL_FINAL/build_bootwin_zero_cal.py \
  --out-dir /tmp/zero-cal-new-output
```

Каталог должен быть новым: входные firmware и старые результаты не перезаписываются.
Необязательный `--stock /path/7951.bin` принимает только точный stock SHA.
Проверяются SHA всех трёх выходов:

| Выход | SHA-256 |
|---|---|
| Zero Cal 14400, 32768 Б | `f0ddb26d396827a4e8e8911abcc824057a2149f74b69284499ce6bb1d63f88fb` |
| Zero Cal 2400, 32768 Б | `e62e9639cb24aa6c75d82a887851bebdf4169a388ce93aae2631c212c6382184` |
| stock+Zero Cal 14400, 65536 Б | `786feadf4711799c4752081de5081c73339ba87d3095398d3670d8ee67705d2b` |

**Это pinned byte-delta reconstruction, не восстановленный assembler build.**
`zero_cal_delta.json`: 32 непересекающихся сегмента, 1539 изменённых байт
между точным stock и опубликованным Zero Cal 14400. Каждый сегмент хранит
ожидаемые старые и новые байты. Реконструкция не читает target BIN; tests отдельно
сравнивают её выход с committed target и SHA256SUMS. Алгоритм прошивки не менялся.

Исторический Zero Cal assembler сохранён без изменений как
`research/7951_BOOTWIN_ZERO_CAL_FINAL/build_bootwin_zero_cal_legacy.py`;
оба старых BOOTWIN builders остались без изменений.
Чтобы восстановить **историческую исходную цепочку**, нужны:

1. `7951_B25_DUAL_STOCK_DIAG.bin` с SHA и исходный builder/архив, создающий его
   из stock (в этой ветке не найден);
2. после него существующие `build_dual_kline_bootwin.py` →
   `build_dual_kline_bootwin_q.py` → сохранённый Zero Cal legacy stage
   создают промежуточные `7951_B25_DUAL_KLINE_BOOTWIN.bin` и
   `7951_B25_DUAL_KLINE_BOOTWIN_Q.bin`.

Если отсутствующий builder использует дополнительные промежуточные файлы,
нужен их manifest/исходники. Один ещё готовый Zero Cal не закрывает этот пробел.

## ROM ↔ RAM: 99 карт отдельно от 51 поля

`zero_cal_manifest.json` генерируется из существующих digest-pinned источников:
`docs/verification/b25_7951_maps.csv` и
`studio/windows/v1.3.6/tests/fixtures/data/stock-scalars.json`.
Хеши текстовых источников `sources_lf_sha256` считаются после нормализации CRLF→LF; пути POSIX. BIN SHA считаются без преобразований. Сам manifest также SHA-pinned в C# core: изменение whitelist не принимается молча.
Все адреса JSON — целые числа, не строки без указанного основания счисления.

- Для каждой записи: ROM file offset, CPU address, размер, RAM address,
  stock bytes/SHA, access и оговорка. `RAM = CPU − 0x9A00`.
- Копия CAL: file `6A00..799B` → RAM `5000..5F9B`, 3996 байт.
  CAL в обоих Zero Cal побайтно stock; boot scan `7DC6..7DD5` остаётся FF.
- **99 тел карт, 1565 байт**, все в `5000..5ECD`; последнее тело заканчивается
  на `5ECE` *не включая*. Host допускает только запись целиком внутри одного тела,
  не в оси/заголовки/указатели/произвольную RAM.
- **51 поле отдельно, READ_ONLY**. Все имеют адрес в копии CAL и patch-window
  допускает эти байты, но это не квалификация live-редактирования полей.
  Не переносим статическую роль/RAW в обещание единиц и безопасного применения.
- Допуск `ALLOWED_MAP_BODY` — whitelist **модельного** host, не допуск реального ECU.
  Блоки не являются атомарным commit всей карты.

## Что действительно реализует target ROM

Основание: Zero Cal guide владельца, старый BOOTWIN_Q клиент как reference
и декодирование **точного target** по уже имеющемуся
`research/M31_405_Project_Bundle_/scripts/disasm_80c196.py`.
Ключевые байтовые участки ROM проверяются `test_rom_dispatch_and_policy_evidence`.
CPU адрес = file offset + `8000`.

| Команда | Запрос на проводе | ROM / host policy |
|---|---|---|
| вход | `A5` без checksum в boot-window | примерно 150 tick, guide ~1,5 с; без триггера KW71 |
| `W` (`57`) | `57 lo hi value XOR` | ROM `5000..5ECD`; host дополнительно map-body manifest |
| `B` (`42`) | `42 lo hi N data[N] XOR` | **ROM 1..32**, host консервативно **1..16** по guide; весь блок в одном теле |
| `R` (`52`) | `52 lo hi N XOR` | ROM N=0 игнорирует, N>32 ограничивает до32; **адресного RAM guard в этой ветке ROM нет**; host только `5000..5F9B`, 1..32 |
| `C` (`43`) | `43 selectorLow selectorHigh XOR` | host только `43 01 00 42` (RAM), `43 02 00 41` (ROM) |
| `Q` (`51`) | **запрещена** | нет ветки dispatch; не добавлять exit из старого клиента |

XOR запросов включает все предыдущие байты, в том числе ASCII-команду.
W/B/C не имеют отдельного подтверждения. Запись в session подтверждается R/read-back;
таймаут либо несовпадение после записи даёт `Uncertain`, без слепых повторов.
`SetBank` отправляет намерение, не объявляет банк подтверждённым.

Важные ROM anchors:

- `FAB6..FACD`: dispatch W/C/B/R, `FACA` → `FD28`, без Q.
- `FB92..FB9C`: guard W; `FBF3` сравнивает B length с `20h`, не `10h`;
  `FC54..FC6B` проверяет начало/конец B.
- `FBB3..FBE8`: R length clamp, передача адреса без RAM guard.
- `FC99..FD25`: C реально различает **1..5**; 3 вызывает `396B`, очищает
  `46C6` и бит `4006.2`; 4 очищает `410E..4119` и пишет `44EA=8000`;
  5 меняет бит `4006.2` по high byte. Эти side-effect selectors не доступны core.
- `FD3B..FDA8`: AA55 stream, 26 байт:
  `AA 55 payload[23] SUM8(payload)`. Только RAW, без выдуманных физических единиц.
- `FF14..FFA3`: ответ R: `5B lo hi N data[N] SUM8(lo,hi,N,data)`,
  checksum **не включает 5B**. Parser отделяет его от AA55 telemetry.

Ровно **один** байт отличается между двумя 32-КиБ target:
file **`69E0`: `0C` (14400) / `4D` (2400)**.
`69E2=B1` в обоих. Старый комментарий builder про 69E2 ошибочен, сами
исторические evidence не переписаны. Это именованные варианты из guide и
проверка байтов, **не измерение baud на аппаратуре**.

## Сеанс и виртуальная модель

`BootwinSession` сериализует запросы одним owner lock; повторный вход/реентерабельный
запрос закрыты. Pure parser принимает фрагменты/шум, проверяет SUM8 и ограничивает
накопление. Таймаут блокирует старый session; поздний ответ не оживляет его.
Wire `Read(waitMilliseconds)` обязан вернуть результат в deadline; пустой
результат трактуется как timeout/disconnect. Wire без `Source=VIRTUAL_MODEL`
отклоняется **до Send**. Реального adapter/port discovery здесь нет.

`BootwinVirtualWire` — **протокольная ECU-модель в памяти, не исполняющая 7951 VM**.
Она независимо разбирает входящие W/B/R/C байты и моделирует CAL, boot-window,
диапазоны patch, чтение и RAM/ROM selector. C3..5 не моделируются.
Модель проверяет обмен/whitelist, но не исполнение патча, echo UART, частоту,
тайминг, reset/watchdog, причинность изменения топлива или двигатель.
Это не переименование прямой записи VM RAM в физический transport proof.

В протоколе **нет request ID, epoch, firmware SHA или криптографической
аутентификации**. Локальный profile SHA — выбранная конфигурация, не результат
чтения ECU. Успешный read-back не доказывает свежесть при replay идентичного
ответа и не доказывает использование карты двигателем.
После timeout/disconnect требуется новый изолированный transport/session;
физические drain/echo/reconnect и защита от задержанных совпадающих ответов
ещё не квалифицированы. Не включать COM на основании этих модельных тестов.

Старый `m31_bootwin_q_client.py` сохранён как reference, но его CLI
немедленно завершается кодом 2 до импорта pyserial. Его `exit/Q` больше нельзя
по ошибке применить к Zero Cal. Импортируемые функции — только historical evidence.

## Проверки и следующий шаг

```sh
python3.12 -B -m unittest discover -s tools/zero_cal -p 'test_*.py' -v
mcs -r:System.Web.Extensions.dll -out:/tmp/BootwinProtocolTest.exe \
  -main:MotronicNative.BootwinProtocolTest \
  studio/v2/host/BootwinProtocol.cs studio/v2/tests/BootwinProtocolTest.cs
mono /tmp/BootwinProtocolTest.exe firmware/7951
```

Windows CI компилирует тест тем же Framework csc, вместе с обычными host sources.
Linux Mono — дополнительная проверка, не Windows GUI proof.
Python: 15 cases. C#: 34 named cases, включая все границы фрагментации,
99 map bodies protocol read/write/read-back/restore, плохие checksum,
timeout/late reply, wrong profile, fields/outside-manifest/locked writes,
запрет Q/C3..5/physical adapter.

Следующее: read-only connection/recorder в StudioHost и отдельная приёмка
виртуального провода с **исполняющим патч 80C196 ECU**, а не только этой моделью.
Затем ограниченный F0FC apply/revert с revision и UNCERTAIN.

### Целостность и fallback: не смешивать уровни

| Свойство | Статус |
|---|---|
| SHA outputs, stock CAL, manifest, variant byte | автоматические offline tests |
| W/B/R протокольная модель и read-back | MODEL_ONLY |
| Штатная firmware checksum/reset/watchdog, шум boot-window на исполняющем ECU | NOT_RUN в этой реализации |
| Возврат KW71 | по guide новый цикл питания без A5; физически NOT_RUN |
| RAM revert | возврат байтов, не адаптаций/состояния двигателя |
| stock+ZeroCal 64К fallback | идентичность/порядок банков; плата/EPROM/A15/recovery NOT_RUN |
| Сохранение RAM после питания/запись EPROM | не реализовано и не обещается |
| COM/реальный ECU/Windows GUI | NOT_RUN, BLOCKED_NATIVE_PROFILE |

Вопросы владельцу: точный ECU/плата/память, baud-вариант, адаптер/драйвер и
существующие физические логи; missing DUAL_STOCK_DIAG builder/inputs; кто
квалифицирует recovery; первый live объём — байт или неатомарная таблица;
нужен постоянный modified BIN или сохранённый RAM-diff.

### Сверка нового HOWTO владельца

Вход `BOOTWIN_ZERO_CAL_PATCH_HOWTO_RU.md` подтверждает CAL/релокацию,
защиту **записи** `5000..5ECD`, UART byte `69E0` и два сценария boot-window.
Они добавлены как отдельные **MODEL_ONLY** cases: тишина/шум → KW71 и
A5 → MODE1/синтетический AA55/W5ECD/read-back/W5ECE blocked.
Это не новая VM-квитанция `rst=0, wd=0`.
READ-окно `5000..5F9B` из guide не расширяет write-whitelist.

В HOWTO у `diag_gate`/`loop_gate` остались ссылки на `480E`; точные байты
target ROM и существующий BOOTWIN builder используют **4814** (mode 0/1/2),
что также проверяется новым ROM-anchor test. Не переносить этот патч на
другую прошивку по одному текстовому HOWTO.
