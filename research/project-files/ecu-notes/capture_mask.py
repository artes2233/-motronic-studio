#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
capture_mask.py -- приём дампа маскированного ПЗУ 80C196 (0x2000-0x3FFF)
с K-Line через UART 2400 8N1.

Скорость подтверждена на стенде: BAUD_RATE = 0x4D при прескалере /64
(12 МГц / (64 * 78) = 2403.8 бод), реально принято на 2400.
(В отчёте LOGGER_ONLINE_REVIEW.md было ошибочно указано 9615 бод — это
неверно, см. поправку ниже.)

Прошивка p405_kline_dumper.bin выдаёт:
    AA 55  <8192 байта: CPU 0x2000..0x3FFF>  55 AA
Затем проверяется сумма байт CPU 0x2080..0x3FFF (должна быть 0x5089).

Пример:
    python capture_mask.py COM5
    python capture_mask.py COM5 --out mask_rom_80c196.bin --timeout 25
    python capture_mask.py COM5 --raw raw.bin        # сохранить всё принятое
"""
import argparse
import sys
import time

try:
    import serial
except ImportError:
    sys.exit("Нужен pyserial:  pip install pyserial")

START = b"\xAA\x55"
END = b"\x55\xAA"
MASK_LEN = 0x2000          # 8192
MASK_BASE = 0x2000
CHECK_FROM = 0x2080        # сумма считается с 0x2080
CHECK_EXPECT = 0x5089      # слово по адресу CPU 0xFFFA во внешнем ПЗУ


def read_exact(ser, n, deadline):
    buf = bytearray()
    while len(buf) < n:
        if time.time() > deadline:
            raise TimeoutError(f"принято {len(buf)} из {n} байт")
        chunk = ser.read(n - len(buf))
        if chunk:
            buf += chunk
    return bytes(buf)


def sync_start(ser, deadline, raw=None):
    """Ждём маркер AA 55 (сырые байты до маркера можно сохранить)."""
    win = bytearray()
    skipped = bytearray()
    while True:
        if time.time() > deadline:
            raise TimeoutError("маркер AA 55 не найден")
        b = ser.read(1)
        if not b:
            continue
        win += b
        if len(win) > 2:
            skipped.append(win.pop(0))
        if bytes(win) == START:
            if raw is not None:
                raw.extend(skipped)
            return skipped
        if len(win) == 1 and win[0] != START[0]:
            skipped.append(win.pop(0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("port", help="COM5 / /dev/ttyUSB0")
    ap.add_argument("--baud", type=int, default=2400)
    ap.add_argument("--out", default="mask_rom_80c196.bin")
    ap.add_argument("--raw", default=None, help="сохранить все принятые байты")
    ap.add_argument("--timeout", type=float, default=25.0,
                    help="секунд на маркер + 8194 байта (дамп ~8.6 с)")
    args = ap.parse_args()

    ser = serial.Serial(args.port, args.baud, bytesize=8, parity="N",
                        stopbits=1, timeout=0.2)
    t0 = time.time()
    deadline = t0 + args.timeout
    raw = bytearray() if args.raw else None
    try:
        skipped = sync_start(ser, deadline, raw)
        print(f"маркер AA 55 найден (пропущено {len(skipped)} байт), приём...")
        data = read_exact(ser, MASK_LEN, deadline)
        tail = read_exact(ser, 2, deadline)
        if raw is not None:
            raw += data + tail
            open(args.raw, "wb").write(raw)
            print(f"raw: {args.raw} ({len(raw)} байт)")
        if tail != END:
            print(f"ВНИМАНИЕ: маркер конца {tail.hex(' ').upper()} != 55 AA")
    except TimeoutError as e:
        print(f"ОШИБКА: {e}")
        return 1
    finally:
        ser.close()

    open(args.out, "wb").write(data)
    calc = sum(data[CHECK_FROM - MASK_BASE:]) & 0xFFFF
    dt = time.time() - t0
    print(f"сохранено: {args.out} ({len(data)} байт) за {dt:.2f} с")
    print(f"сумма CPU 0x{CHECK_FROM:04X}-0x3FFF = 0x{calc:04X}, "
          f"ожидалось 0x{CHECK_EXPECT:04X}: {'OK' if calc == CHECK_EXPECT else 'НЕ СОВПАЛО'}")
    print(f"0x2000: {data[:16].hex(' ').upper()}")
    print(f"0x2080: {data[0x80:0x90].hex(' ').upper()}")
    if calc != CHECK_EXPECT:
        print("Проверьте: тот ли дамп/маска, не потеряны ли байты, верный ли кварц.")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
