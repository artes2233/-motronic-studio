# M43 661 — обычные C535 периферийные функции в строгой CPU-модели

База 2d90e2a466a9da4f4271f6af39a053471cd096e9. Exact проверенный код 6aea16b74544408aac3453660c87bdbe6f074be5. [CI 53205245624/job164761316416 SUCCESS](https://github.com/artes2233/-motronic-studio/actions/runs/53205245624/job/164761316416).

## Что стало работать внутри CPU

- `core51.inc`: один необязательный SFR write filter, по умолчанию пустой, прежняя логика не меняется. `qualified_c535.hpp`: отдельная opt-in CPU/board оболочка, для подтверждённой схемы 661 S700 SAB80C535, а не автоматический режим для любого BIN.
- Интеграция существующего `Watchdog535` с фактическими 8051 SFR instructions: IP0.6 (WDTS) аппаратно read-only, IEN1.6 SWDT, IEN0.6 WDT, transient flags, точная последовательность однократных SETB WDT→SETB SWDT. Непроверенные инструкции с установкой флага — явная SFR_UNAVAILABLE (даже при уже активном pulse). Таймер до инструкции preflight; watchdog timeout не допускает её side effect. При timeout модель CPU переходит в reset и прекращает исполнение, WDTS сохранён; повторный физический restart/внешний reset wiring не утверждается. Отдельно cold powerCycle очищает состояние. Гранулярность machine cycles, не subcycle.
- `ClockOut` из V12 C515/C535 manual component: фактический ADCON.6 и latch P1.6, документированный 661 oscillator 12 MHz ⇒ 1 MHz logical model, только если phase явно предоставлена; phase4/5 high, phase0 low. Нет выдуманного сигнала на S702, не измерено осциллографом. Полученный sample относится к состоянию на границе, не к непрерывному board clock.
- Обычная ADC подключена к раннему `AnalogModel` 661: реальные CPU SFR conversion fixture читает model result по схеме батарейного делителя; VAM/IAT/CLT/TPS только при отдельно заданном nominal source/reference. O2/knock/неизвестный range → unavailable. Никакого native ROM ADC чтения до первой границы не было.
- Внешние записи/чтения, SRAM, serial остаются fail-closed. Не переносили старую M42 B30074 последовательность на новый B58011 как достоверную. Не вмешивались в авторизацию EWS, неизвестные аппаратные входы и калибровки. Никакого двигателя или отдельного UI-профиля из этого не создавали.

## Реально выполненные тесты

```sh
g++ -std=c++17 -O2 -fsanitize=undefined -fno-sanitize-recover=all tools/m43_phase_bench/test_qualified_c535.cpp -o qualified
./qualified original_661.bin firmware/m17/mask.bin
```

CI заранее проверяет SHA-256 точных оригинальных полных архивов 661 (`50e30e78bf4af8ec78658d3a1c46cc979d68e56ee9a05e4c622abf59d5f0f530`) и 661 KAT (`119440ac26873b94d871f5131676266c38193dd12895bccf5498c859e8df7a8c`), mask (`7091b4dea15a6c35b52609a3ac5db0f4f8196629f0bd2cd388b112c7e2396e62`). SHA до/после совпадают.

| Проверка | Фактический результат |
|---|---|
| CPU instructions WDTS/SWDT/WDT, refresh, unknown writes including active pulse | PASS |
| Watchdog timeout, reset, холодный powerCycle | PASS |
| CLKOUT phase / 1 MHz model | PASS |
| ADC model reading via real CPU SFR; unknown ADC/external write | PASS |
| Stock 661, 661KAT, 2 повтора каждого | **12 инструкций, 18 machine cycles; WDT active, count=11; CLK model 1 MHz; ADC samples=0; stop A081 / EXTERNAL_OUTPUT_UNMODELED; ROM unchanged, engine NOT_RUN** |
| Оригинальные 277/660/661/661KAT old strict | 12/18 unchanged; old observer-only 76/126 to A040, response NOT supplied |
| Stock 276/7914 old virtual engine | PASS 948.96 rpm start, 858.54 idle, 4519.74 load, stop0, resets0; CKP recovery also PASS |
| Stock 276/7914 timed ADC control | PASS 948.98 start, 861.68 idle, 4521.42 load, stop0, resets0; CKP recovery also PASS |

Оригиналы 277/660 не получают автоматического 661-specific analog/clock mapping. 276/7981 отдельный пользовательский файл не был использован и не публиковался; его регрессия остаётся на coordinator локально. Прежние profile checks и `Session.Open/StartVirtual` не менялись, виртуальный запуск этих поздних блоков через пользовательский интерфейс не подтверждён. Для доказательства нужен соответствующий поздний physical S702 ordinary decode/first external operation (отдельное исследование), затем реальный coupled stand без подмены. Текущий прогон расширяет точность CPU **до той же** внешней границы, а не длину исполнения и не подтверждает старт.
