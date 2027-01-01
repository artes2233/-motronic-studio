# Независимый дизассемблер 8051: M43 276 / 277 / 660 / 661 / 661KAT

Проверенная база cf29b89e7eb6ed44f7076d61fd456d43fecde4ae; точный код probe и Ghidra-скрипта 2d8e5c3bc064b3087a3f4c9ef1ced1b3e5b074ab. [Реальный Linux CI 53198080314, job 164738637461 — SUCCESS](https://github.com/artes2233/-motronic-studio/actions/runs/53198080314/job/164738637461).

## Метод

Сторонний Ghidra 11.3.2 из [официального pinned release](https://github.com/NationalSecurityAgency/ghidra/releases/tag/Ghidra_11.3.2_build), язык `8051:BE:16:default`, raw BinaryLoader, start CODE:0000, noanalysis, Java 21. Подготовка 276/277: 32 KiB + оригинальный 8 KiB mask, строго по существующему `assemble()`. 660/661/661KAT: исходные полные 64KiB, mask-prefix проверяется. Входы archive commit 9cee425ca9fd3545d6541188ad90ba318b3b203e. SHA всех источников до/после совпали. Проверены только наблюдаемые до первого неизвестного чтения инструкции (observer игнорирует обычные внешние записи, не поставляет им эффекты или ответы). Никаких исследований EWS или ключей; не traversed прочий код. Двигатель NOT_RUN. Строгий внешний stop остаётся неизменным.

Скрипт сравнивает фактический следующий PC собственной модели со статическим fallthrough/переходом Ghidra; для возврата не утверждает независимое динамическое вычисление стека. Мнемоника/длина выведены реальным Ghidra. Машинные циклы берутся из нашей модели, а не Ghidra. MAME unidasm на доступной машине не установлен; официальный Ubuntu mame-tools не содержит этого executable. Отдельный агент проверяет MAME для другой ECU семьи.

Команды (точный workflow `.github/workflows/m43-8051-disasm.yml`):
```sh
g++ -std=c++17 -O2 -Itools/m43_phase_bench tools/m43_phase_bench/disasm/prefix.cpp -o prefix
./prefix original.bin firmware/m17/mask.bin assembled.bin > pcs.trace
analyzeHeadless /tmp/project prefix -import assembled.bin -loader BinaryLoader -processor 8051:BE:16:default -noanalysis -scriptPath tools/m43_phase_bench/disasm -postScript Prefix8051.java pcs.trace -deleteProject
```

## Фактический результат

Все 5 образов: 76 завершённых инструкций, 75 статически подтверждённых переходов, 1 RET (динамический target независимо не верифицирован), 126 model machine cycles, затем Ghidra декодирует первый недоступный MOVX, никакого ответа не подано.

| ROM | Переход из общего 20E0 | Первая обычная внешняя запись, PC | Первый unavailable MOVX, PC |
|---|---|---|---|
| 276 | 6000 | 600C | 7BD5 |
| 277 | 5B00 | 5B0C | 787A |
| 660 | 6600 | 660C | 915B |
| 661 | 6600 | 660C | 915B |
| 661KAT | 6600 | 660C | 915B |

Существующая строгая граница hardware остаётся первой неизвестной внешней записью. Пассивное совпадение управления не доказывает всё ISA, время физической шины, S702, разрешение или запуск. Рабочий контроль 276 в отдельном ранее выполненном engine test не следует путать с этим ограниченным observer.

## Новая конкретная ошибка полноты CPU-модели (обычная периферия)

Общий reset CODE:0000 LJMP 0073. Независимый Ghidra определил MOV в 0073/0075/0077, SETB в 0079. На оригинальных байтах общего mask подтверждаются чтение IP0 (A9), получение WDTS bit6, SETB IEN1.6/SWDT в 0079. У 661/661KAT начальная пара в 6600/6602 — SWDT, ADCON.6 CLKOUT; см. также исследование параллельной семьи V12. По [Siemens/Infineon manual 80x515, с.105–106](https://www.keil.com/dd/docs/datashts/infineon/80x515_um.pdf), watchdog SAB80C535 стартует SWDT, WDTS аппаратный read-only, внешний reset выключает WDT, timeout FFFCh при 12 MHz = 65532 µs, внутренний reset длится 4 machine cycles и не выключает WDT. Consecutive WDT→SWDT с однократной инструкцией очищает счётчик; оба флага автоматически сбрасываются через 2 цикла. Простой SWDT уже работающего WDT не refresh. Существующий `core51.inc` ведёт SFR как обычные байты; нет watchdog counter/reset cause/auto clear. Cold prefix не доказывает watchdog reset behavior. `ADCON.6` аналогично не выводит физический CLK в общей модели. По manual 80x515 CLKOUT P1.6 fosc/12, high S3P1+S3P2, duty 1:6; отдельную модель CLKOUT делает V12 агент, не дублируем.

`c535_watchdog.hpp` и отдельный тест реализуют документированное обычное поведение без подключения к общему core/default и без вмешательства в запуск. Явная instruction-end convention, machine-cycle granularity; subcycle/board-level reset не подтверждены, модель не является фактом native feedback. Тест: `g++ -std=c++17 -O2 -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=all tools/m43_phase_bench/test_c535_watchdog.cpp -o test_wdt && ./test_wdt`. Фактический [CI 53198386212, job 164739605930 — SUCCESS](https://github.com/artes2233/-motronic-studio/actions/runs/53198386212/job/164739605930) на exact code b2547dbad73291d928118e4e721fc669e2aa5c70. Вывод: `PASS C535 watchdog ordinary start, transient flags, consecutive refresh, invalid refresh, 65532-cycle timeout, four-cycle internal reset, retained WDTS, external reset; COMPONENT_ONLY`. Проверка UBSan прошла. Никакой ROM этим тестом не исполнялся и общий CPU не изменён.

До первой неизвестной внешней операции в наблюдаемом префиксе обычная ADC conversion не была исполнена; предыдущая квалификация аналоговой схемы остаётся модельной. Нет нового подтверждённого физического значения из S702. ROM не модифицированы, auth UNAVAILABLE, двигатель NOT_RUN. Нужны пассивные данные именно плат с поздней ревизией S702 и отдельная native watchdog/CLKOUT waveform/reset qualification. Не включать watchdog component в рабочий старый 276 до регрессии.

## SHA-256 (из CI)
```
7091b4dea15a6c35b52609a3ac5db0f4f8196629f0bd2cd388b112c7e2396e62  firmware/m17/mask.bin
c02ae83ed77a1f896307edce297d445ae7ae023e96bc4a4da0a0036840e02193  /home/runner/work/-motronic-studio/-motronic-studio/archive-input/firmware/archive/Прочее/старый дамп без ID/316_914_276__ori.bin
31b3e1ecc69f2d3bf84f34e9c116440b125f85a58c51a738f91896edb1c408d6  /home/runner/work/-motronic-studio/-motronic-studio/archive-input/firmware/archive/Прочее/старый дамп без ID/277check.BIN
92307b09c3573b0b95fc925ecdabf13f4f28b5baa5565bf2eaed80a31c417daf  /home/runner/work/-motronic-studio/-motronic-studio/archive-input/firmware/archive/M5.2 661/KAT.BIN
50e30e78bf4af8ec78658d3a1c46cc979d68e56ee9a05e4c622abf59d5f0f530  /home/runner/work/-motronic-studio/-motronic-studio/archive-input/firmware/archive/M5.2 661/M43.BIN
119440ac26873b94d871f5131676266c38193dd12895bccf5498c859e8df7a8c  /home/runner/work/-motronic-studio/-motronic-studio/archive-input/firmware/archive/M5.2 661/M43_KAT.BIN
f97ae9223f9a2837fd78294872c5f520faf665884881d6a350e688c463d3ad4a  /home/runner/work/_temp/276.bin
ef92ff540c6a63690fc7109117a365b890c5e4d6e2c12bdbca06adcdba0b2bf9  /home/runner/work/_temp/277.bin
92307b09c3573b0b95fc925ecdabf13f4f28b5baa5565bf2eaed80a31c417daf  /home/runner/work/_temp/660.bin
50e30e78bf4af8ec78658d3a1c46cc979d68e56ee9a05e4c622abf59d5f0f530  /home/runner/work/_temp/661.bin
119440ac26873b94d871f5131676266c38193dd12895bccf5498c859e8df7a8c  /home/runner/work/_temp/661KAT.bin
```
