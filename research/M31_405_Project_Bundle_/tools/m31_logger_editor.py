#!/usr/bin/env python3
"""
Bosch Motronic M3.1 (0 261 200 405) — Живой K-line логгер и онлайн-редактор.
Работает с прошивкой p405_w27c512_logger_online_64k.bin (10400 бод, 8N1, без L-line).

Управление в реальном времени:
  Q / A : Топливо +1% / -1% (ячейка 0x4304, 0x80 = 100%)
  W / S : УОЗ +0.75° / -0.75° (ячейка 0x4306, 0x80 = 0.0°)
  R     : Сбросить онлайн-правки в сток (0x80 / 0x80)
  X     : Выход и сохранение CSV-лога
"""

import argparse
import csv
import os
import struct
import sys
import time
from datetime import datetime

try:
    import serial
except ImportError:
    print("Ошибка: не установлен pyserial. Установи: py -m pip install pyserial")
    sys.exit(1)

IS_WIN = os.name == "nt"
if IS_WIN:
    import msvcrt


def poll_key():
    if IS_WIN:
        if msvcrt.kbhit():
            ch = msvcrt.getch()
            try:
                return ch.decode("ascii", errors="ignore").lower()
            except Exception:
                return None
    return None


def send_write(ser, addr, val):
    val = max(0, min(255, int(val)))
    pkt = bytes([0x57, addr & 0xFF, (addr >> 8) & 0xFF, val])
    ser.write(pkt)
    ser.flush()


def decode_frame(payload):
    rpm_raw, maf_raw, tl_raw, ti_raw = struct.unpack_from("<HHHH", payload, 0)
    ign_raw = payload[8]
    clt_raw = payload[9]
    vbat_raw = payload[10]
    tps_raw = payload[11]
    o2_raw = payload[12]
    b6 = payload[13]
    b7 = payload[14]
    fuel_trim = payload[15]
    ign_trim = payload[16]

    return {
        "rpm": rpm_raw / 4.0,
        "maf_raw": maf_raw,
        "maf_kgh": maf_raw / 8.0,
        "tl": tl_raw,
        "ti": ti_raw,
        "ign_deg": ign_raw * 0.75 - 22.5,
        "clt_c": clt_raw * 0.75 - 48.0,
        "vbat": vbat_raw * 0.068,
        "tps": tps_raw,
        "o2": o2_raw,
        "wot": bool(b6 & 0x01),
        "idle": bool(b6 & 0x02),
        "crank": bool(b6 & 0x04),
        "fuel_cut": bool(b7 & 0x40),
        "fuel_trim_raw": fuel_trim,
        "fuel_trim_pct": (fuel_trim / 128.0) * 100.0,
        "ign_trim_raw": ign_trim,
        "ign_trim_deg": (ign_trim - 128) * 0.75,
    }


def main():
    parser = argparse.ArgumentParser(description="Motronic M3.1 (405) Live Logger & Online Editor")
    parser.add_argument("port", help="COM-порт кабеля VAG KKL (например COM12)")
    parser.add_argument("-b", "--baud", type=int, default=10400, help="Скорость (по умолчанию 10400)")
    args = parser.parse_args()

    csv_name = f"m31_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    print(f"Подключение к {args.port} ({args.baud} 8N1)...")
    print(f"Лог будет сохранён в: {csv_name}")
    print("Клавиши: [Q/A] Топливо +/- | [W/S] УОЗ +/- | [R] Сброс в сток | [X] Выход\n")

    buf = bytearray()
    frames = 0
    fuel_target = 0x80
    ign_target = 0x80
    synced_targets = False
    last_print = 0.0

    with serial.Serial(args.port, args.baud, bytesize=8, parity="N", stopbits=1, timeout=0.05) as ser, \
         open(csv_name, "w", newline="", encoding="utf-8") as fcsv:
        writer = csv.writer(fcsv, delimiter=";")
        writer.writerow([
            "time_s", "RPM", "MAF_raw", "MAF_kgh", "Load_tl", "Inj_ti",
            "Ign_deg", "CLT_C", "Vbat_V", "TPS_raw", "O2_raw",
            "WOT", "Idle", "Crank", "FuelCut", "FuelTrim_%", "IgnTrim_deg"
        ])
        t0 = time.time()

        while True:
            chunk = ser.read(64)
            if chunk:
                buf.extend(chunk)

            # Parse AA 55 + 17 payload + 1 sum8 = 20 bytes
            while len(buf) >= 20:
                idx = buf.find(b"\xAA\x55")
                if idx < 0:
                    del buf[:-1]
                    break
                if idx > 0:
                    del buf[:idx]
                if len(buf) < 20:
                    break
                frame = buf[2:19]
                csum = buf[19]
                if (sum(frame) & 0xFF) == csum:
                    del buf[:20]
                    d = decode_frame(frame)
                    frames += 1
                    if not synced_targets:
                        fuel_target = d["fuel_trim_raw"]
                        ign_target = d["ign_trim_raw"]
                        synced_targets = True

                    now = time.time()
                    writer.writerow([
                        f"{now - t0:.3f}", f"{d['rpm']:.0f}", d["maf_raw"], f"{d['maf_kgh']:.1f}",
                        d["tl"], d["ti"], f"{d['ign_deg']:.2f}", f"{d['clt_c']:.1f}",
                        f"{d['vbat']:.2f}", d["tps"], d["o2"],
                        int(d["wot"]), int(d["idle"]), int(d["crank"]), int(d["fuel_cut"]),
                        f"{d['fuel_trim_pct']:.1f}", f"{d['ign_trim_deg']:+.2f}"
                    ])

                    if now - last_print >= 0.15:
                        last_print = now
                        flags = (
                            ("WOT " if d["wot"] else "") +
                            ("ХХ " if d["idle"] else "") +
                            ("ПУСК " if d["crank"] else "") +
                            ("FCUT " if d["fuel_cut"] else "")
                        ).strip() or "НОРМ"
                        line = (
                            f"\rRPM:{d['rpm']:5.0f} | MAF:{d['maf_kgh']:5.1f}кг/ч | "
                            f"УОЗ:{d['ign_deg']:5.1f}° | ОЖ:{d['clt_c']:5.1f}°C | "
                            f"АКБ:{d['vbat']:4.1f}В | ДПДЗ:{d['tps']:3d} | O2:{d['o2']:3d} | "
                            f"Топл:{d['fuel_trim_pct']:5.1f}% УОЗ_сдв:{d['ign_trim_deg']:+5.2f}° | "
                            f"[{flags}] (#{frames})   "
                        )
                        sys.stdout.write(line)
                        sys.stdout.flush()
                else:
                    del buf[:2]

            k = poll_key()
            if k == "x":
                print(f"\nВыход. Сохранено кадров: {frames} -> {csv_name}")
                break
            elif k == "q":
                fuel_target = min(0xFF, fuel_target + 1)
                send_write(ser, 0x4304, fuel_target)
            elif k == "a":
                fuel_target = max(0x20, fuel_target - 1)
                send_write(ser, 0x4304, fuel_target)
            elif k == "w":
                ign_target = min(0xC0, ign_target + 1)
                send_write(ser, 0x4306, ign_target)
            elif k == "s":
                ign_target = max(0x40, ign_target - 1)
                send_write(ser, 0x4306, ign_target)
            elif k == "r":
                fuel_target = 0x80
                ign_target = 0x80
                send_write(ser, 0x4304, 0x80)
                time.sleep(0.03)
                send_write(ser, 0x4306, 0x80)


if __name__ == "__main__":
    main()
