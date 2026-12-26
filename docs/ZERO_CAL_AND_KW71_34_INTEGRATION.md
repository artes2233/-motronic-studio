# Подключение BOOTWIN_ZERO_CAL и всех 34 функций KW71 в Motronic Studio (WPF)

## Новые файлы патча
- `studio/wpf/Services/BootwinZeroCalClient.cs` — прямой C#-клиент `MODE_1` (`AA 55`, `SUM8`, `14400`/`2400`, окно `0xA5`, `R`/`W`/`B`, блокировка `>= 0x5ECE`, переключение банков `1`/`2`, `BackupRam`/`RestoreRam` на `3790` Б).
- `studio/wpf/Services/Worker12All34JobsBridge.cs` — мост к `worker_12mhz_coupled_m50` для всех **34** функций `DME31` (`01`..`34`), с честным пробросом `OK` / `READ` / `ACK` / `REPLY` / `NAK_0x0A` / `UNAVAILABLE`.

## Применение
```bash
git apply PR10_ZeroCal_And_All34_KW71.patch
```

## Примечания
- В стоковой лямбдовой `7951.bin` команды `CO_ABGLEICH_*` (`0x21`/`0x22`/`0x23`) есть в таблице `0x8068`, но обработчик `0xB8C5` возвращает `NAK_0x0A` при невыполненных условиях кодирования/режима.
- Команды `STEUERN_*` (`0x04`) и `UPROG_AUS` (`0x0C`) требуют `rpm = 0`; на заведённом двигателе `7951.bin` отвечает `NAK_0x0A`.
- В `BOOTWIN_ZERO_CAL` возврат из `MODE_1` в заводской `KW71` выполняется через выкл/вкл `KL15` без отправки `0xA5` (`CAL` `0x6A00..0x799B` — 0 байт отличий от стока).
