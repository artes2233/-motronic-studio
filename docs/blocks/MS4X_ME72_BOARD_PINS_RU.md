# MS42/MS43 и ME7.2 — функциональные модели компонентов и уточнение границы
Основной код C167, образы и прежние имена профилей не меняются. Ветка основана на d6a1427cf7ddd7f5aeb30543ab13dafba9edf811.

## Подтверждено первичной документацией
* C167CR, руководство Infineon V3.1, §§9.2, 9.5, Table 9-5/9-6: BUSCON3 84AF и 85AE означают не только 16-битный demux и BUSACT, но **CSWEN=1, CSREN=0, то есть CS3 активен только на цикле записи**. При чтении CS3 не активен. Для MS42 84AF MCTC=15 (0 wait states), для MS43 85AE MCTC=14 (1 wait state). Это поле MCTC, не полное число циклов процессора; READY выключен. Адрес 010000–010FFF или 080000–080FFF. CSSEL из аппаратных strap считывается RP0H, но его значение в candidate CPU — не измерение платы.
* 8-битный U62H64SA (ZMD, 8192 ячейки) — обнаруженная маркировка на фото обеих плат. Реализован функциональный интерфейс выводов CE1/CE2/WE/OE, адрес 13 бит, Hi-Z отдельно от неизвестных данных, volatile memory с явным unknown после потери питания. Время доступа/питание и трассировка не эмулируются, транзакция требует стабильных входов и завершённого цикла записи.
* 74HCT574 — отдельный компонент, отмеченный на фото MS43; модель 8-битного регистра, запись только на фронте CP 0→1, OE отключает выход и не меняет сохранённое значение. Не выдавать эту модель за фактически выбранный внешний чип.
* Мультиплексор MC74HC4851A остаётся независимой предыдущей моделью.

CS3 write-qualified — важное отличие. Нельзя автоматически считать окно полноценной RW SRAM: найденная логика выбора допускает write-only peripheral, например edge-clocked register через дополнительную схему. Это не доказательство назначения регистра, ни конкретного соединения. Нужна реальная разводка сигнала P6.3 и связанных выводов. Отклик не назначается. Ни один из новых компонентов не подключён к памяти CPU или двигательным управляющим сигналам.

ME7.2 368125: на двух точных архивных образах ранее observed candidate 0x009218 write under default CS0, 3 instructions/10 model clocks, а четыре других образа имеют первые 32 КиБ FF. Добавлен отдельный вывод BUSCON0 и RP0H только из candidate CPU. Полноразмерное тело файла не доказывает OEM reset mapping. Нельзя использовать SRAM из Siemens как ответчик Bosch. Не добавлялись другие режимы исполнения, изменённые ROM или ответы на неизвестное устройство.

## Источники
[Infineon C167CR User Manual, стр. 185–186, 197–202 PDF](https://opengk.org/images/1/15/Infineon_C167CR_user_manual_march_2000.pdf#page=185),
[ZMD U62H64SA, таблица состояний, стр. 2](https://www.ms4x.net/images/b/bc/ZMD_U62H64SA.pdf#page=2),
[Nexperia 74HC/HCT574](https://assets.nexperia.com/documents/data-sheet/74HC_HCT574.pdf),
[MS42 PCB markings](https://www.ms4x.net/wiki/Siemens_MS42_PCB_Components),
[MS43 PCB markings](https://www.ms4x.net/wiki/Siemens_MS43_PCB_Components).
Последние два источника — community evidence, не OEM netlist.

## Приёмка
Новый workflow на точных SHA оригинальных файлов проверяет U62H64SA 16 комбинаций выводов и 8192 ячейки, 74HCT574 фронт/OE, C167 size alignment/reserved/CS mode/strap readiness, прежний аналоговый MUX, два MS42 и один MS43 bounded reset, два ME7.2 368125 candidate и четыре erased-prefix refusal. Golden boundary не ослабляется. Все входные файлы хешируются до и после. Результаты workflow отдельно от этой спецификации.
Статусы до подключения реальной схемы: COMPONENT_MODEL_ONLY, CS3_DEVICE_UNVERIFIED, ME72_RESET_MAP_UNVERIFIED, ENGINE_NOT_RUN, PHYSICAL_NOT_RUN.
