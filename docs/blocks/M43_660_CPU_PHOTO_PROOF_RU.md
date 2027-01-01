# Bosch 660 / 1267355934 — подтверждение обычной CPU части по фото и отдельный строгий прогон

База 31a52f77c4581187167de83b53d05963223c6e24, проверенный код 5f811f79034b3b5fd3be360fd44dd08d10d3c8be. [Реальный CI 53206924606/job164766659588 SUCCESS](https://github.com/artes2233/-motronic-studio/actions/runs/53206924606/job/164766659588).

## Новая физическая находка, не копия 661

Открыты три изображения из [карточки использованного оригинального ECU 660/5934](https://www.ecufile.net/ecu-file-description/BOSCH-M1.7.3-0261203660-BMW-E36-316i-1.6i-8V-102HP-1432521-12141432521-1267355934/21752/): [корпус](https://www.ecufile.net/static/images_files/ECU_BACK_hlgYKxh.JPG), [этикетка](https://www.ecufile.net/static/images_files/ECU_LABEL_02_KS18PSA.JPG), [PCB](https://www.ecufile.net/static/images_files/ECU_PCB_02_MTH4jRH.JPG). Последнее реально просмотрено и отдельно увеличено из 1920×1440: на внешней памяти маркировка `1 267 355 934`, `0 261 203 660`; на CPU `SIEMENS B 58451`, `BD 26855…`, Intel. Это физическое фото продавца, а не заводская схема и не доказательство всех ревизий.

Сопоставлена физическая [фотография 661](https://www.e30tuner.com/assist/m173re/M1p7p3_661_02.jpg), опубликованная bmwman91 [в отчёте о платах](https://www.r3vlimited.com/board/forum/e30-technical-forums/engine-drivetrain/alternative-tuning-w-a-r-megasquirt-etc/375887-documentary-motronic-1-7-diy-reverse-engineering/page4), увеличен участок CPU исходного 1280×960 изображения: та же читаемая `SIEMENS B 58451`, `BD 26855…`. Его [схема конкретного 661](https://www.e30tuner.com/assist/m173re/M1p7p3_Sch.pdf) указывает S700 SAB80C535. Оба изображения дают сильное подтверждение применимости одной модели обычных CPU SFR к этим экземплярам; это не официальный cross-reference B58451 и не proof конкретной маски/EA strap. Входной KAT.BIN — полный 64KiB с проверенным mask-prefix, без реконструкции/усечения.

**Различие**: соседний Sharp IC на фото 660 маркирован B58022; на исходной 661 фотографии — B57926. Точное назначение, ёмкость, разводка S702/CE этого B58022 и тип S702 у 660 из фото не установлены. Q700 кварц и оборот 660 в открытых обычных источниках не найдены с читаемой маркировкой. Схему аналоговой части 661, SRAM, физический 12 MHz, S510, B58011 или старый B30074 переносить автоматически нельзя.

## Что реально изменено

`qualified_c535.hpp`: добавлен явный режим Board::M173_660 только для обычной CPU части на основании совпавшей маркировки и независимого Ghidra decode. Сохраняются existing 661 constructor, проверка полного 64KiB, watchdog/WDTS/SWDT/WDT и логический CLKOUT route с явной фазой. При 660 `clockHz()` возвращает UNAVAILABLE (нет доказанной частоты кварца); все ADC inputs возвращают UNAVAILABLE даже при подаче nominal model/reference, SRAM decode не подставляется. Board::Late277 не принимается. Физические значения не имитируются, никаких ответов неизвестной периферии или EWS и никаких правок BIN.

Тест выполняет реальные CPU SFR instructions и отдельно отрицательные случаи: все 8 ADC; SRAM; неправильная плата. Остаётся строгий stop на первой неизвестной внешней записи. Старый пользовательский passive 10s из USER_PROBE_REVIEW_RU.md (5 352 415 инструкций на 660) не повторяли, не выдаём его за запуск; это прежние фиксированные предположительные входы без доказанного устройства.

Команда, через отдельный exact-stock тестовый entry point:
```sh
g++ -std=c++17 -O2 -fsanitize=undefined -fno-sanitize-recover=all tools/m43_phase_bench/test_qualified_c660.cpp -o qualified660
./qualified660 KAT.BIN firmware/m17/mask.bin
```

CI проверяет SHA-256 stock KAT.BIN `92307b09c3573b0b95fc925ecdabf13f4f28b5baa5565bf2eaed80a31c417daf`, mask `7091b4dea15a6c35b52609a3ac5db0f4f8196629f0bd2cd388b112c7e2396e62`, stock 661/661KAT и 276 до и после.

| Реальная проверка | Результат |
|---|---|
| Exact 660 SFR CPU и отрицательные board checks | PASS |
| 660/5934 stock, два повтора | 12 completed / 18 machine cycles, WDT_ACTIVE=1, count=11, CLKOUT_LOGICAL_ROUTE=1, actual clock Hz UNAVAILABLE, ADC samples=0, A081 EXTERNAL_OUTPUT_UNMODELED, ROM unchanged, engine NOT_RUN |
| 661 / 661 KAT, два повтора каждого | prior qualified 12/18, 1 MHz model, same strict first external write; PASS |
| 276/7914 original virtual motor | старый start/drive/stop/CKP recovery PASS, zero resets |
 
## Почему старый двигатель 276 не запускает полный 660

В существующем `tools/worker12/m17.inc` старый рабочий двигатель привязан к 32KiB ROM плюс mask и конкретной layout-топологии. Он возвращает предположительные external I/O значения для своей модели и не содержит квалифицированного 660 ASIC. Full 64KiB 660 нельзя передать ему без смены layout/декодирования. Обрезать BIN или отключать profile checks недопустимо. `Session.Open`/Bench capability/StartVirtual не менялись, пользовательская программа не получила подтверждённого engine path для 660; этот тест CPU-only и не продаётся как startup. Пользовательские private BIN отдельны от использованных здесь исходных архивов: они не читались/не публиковались/не модифицировались и не подменялись этим контрольным KAT.

Реальный следующий блокер — доказательство обычного декодирования первой внешней операции на **конкретном 660** (S702 маркировка, обе стороны PCB, подтверждённое назначение XDATA config/CE, passive board observation), затем отдельно обычные входы/выходы. До этих данных не расширять qualified bus response. Этот шаг расширяет evidence применимости CPU, не число допущенных внешних операций.
