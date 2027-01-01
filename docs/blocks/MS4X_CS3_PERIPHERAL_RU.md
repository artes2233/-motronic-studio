# MS42/MS43: CS3 и независимый аналоговый мультиплексор

Статусы разделены: CPU_PREFIX; CS3_DEVICE_UNVERIFIED; MUX_MODEL_ONLY; ENGINE_NOT_RUN.

MS42 0110AD/0110C6: ADDRSEL3 0100, BUSCON3 84AF (окно 010000–010FFF). MS43 430066: ADDRSEL3 0800, BUSCON3 85AE (080000–080FFF). C167CR: BTYP=10 — 16-битная немультиплексированная шина, BUSACT=1, CS3 = P6.3, вывод 4 корпуса P-MQFP-144. Это настройки CPU и вывод корпуса, не трассировка платы. Оба документа PCB перечисляют U62H64SA 8K×8; MS43 дополнительно 74HCT574D. Ни маркировка SRAM, ни размер окна не доказывают назначение CS3. Отсутствует подтвержденная схема сети P6.3 до конечного устройства и его линий управления. Не назначено ни RAM, ни ASIC, ни latch. Строгий пробник фиксирует CPU PC/адрес попытки записи и останавливается; не дает ответов, не записывает ROM. 

Отдельно реализован идеальный статический селектор MC74HC4851A: 8 каналов, выбор CBA, inhibit, неизвестный вход не становится нулем. На описанных платах выводы 12/X3 ECT, 14/X1 IAT, 15/X2 oil. Роли — свидетельства платы, не точная ревизия для каждого ROM; назначение ADC и управляющих выводов C167 не доказано. Модель не привязана к CPU, CS3, датчикам двигателя; не моделирует Ron, переходные процессы или ADC. Числа теста синтетические электрические входы, не штатная телеметрия.

Источники: [Infineon C167CR product brief, pin diagram](https://www.infineon.com/assets/row/public/documents/10/45/c167cr-pb.pdf#page=2); [Infineon C167CR User Manual, external bus](https://opengk.org/images/1/15/Infineon_C167CR_user_manual_march_2000.pdf); [onsemi MC74HC4851A datasheet, function table and logic](https://www.onsemi.com/download/data-sheet/pdf/mc74hc4851a-d.pdf#page=2); фото и маркировка [MS42 PCB](https://www.ms4x.net/wiki/Siemens_MS42_PCB_Components), [MS43 PCB](https://www.ms4x.net/wiki/Siemens_MS43_PCB_Components). Последние два источника — сообщество, а не заводская netlist.

Следующее доказательство: точная идентификация ревизии PCB для SW, схема/прослеженная сеть CS3 (P6.3), связанные линии адреса, данных, /RD и /WR либо ведомость измерений. До этого запуск полного двигателя не подтвержден.
