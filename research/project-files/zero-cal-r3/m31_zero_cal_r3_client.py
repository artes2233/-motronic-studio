#!/usr/bin/env python3
"""Клиент для 7951_ZERO_CAL_R3 (BMW Motronic M3.1, 0 261 200 405).

Скорость по умолчанию 2400 8N1. Для сборки 14400: --baud 14400.
  enter                            - вход в онлайн: зажигание включено, мотор стоит или работает
  log <out.csv> [--seconds N]      - телеметрия по запросу, запись в CSV
  version                          - показать отметку версии прошивки
  read / write / write-block / mode / backup / restore

Отличия от m31_bootwin_q_client.py:
  1) ЭБУ молчит, пока его не спросят. Кадры AA 55 запрашивает команда C 03 n: n кадров подряд.
  2) Пока ЭБУ передаёт, он не слушает: следующая команда идёт только после ответа.
  3) При сбое команда повторяется после паузы 0,3 с, за это время ЭБУ сбрасывает недопринятую.
  4) На 14400 между байтами нужна пауза 4 мс, иначе ЭБУ теряет байты. На 2400 пауза не нужна.
  5) Перед записью и логом (write, write-block, restore, mode, log) клиент читает отметку версии ZCAL-R3
     по адресу 0xFF9D. Если её нет, он ничего не пишет.
  6) В кадре байт 23 - команда клапану ХХ (0x465B), байт 24 - АЦП лямбда-зонда (0x4640).
"""
import argparse
import csv
import pathlib
import sys
import time

RAM_MIN = 0x5000
RAM_READ_MAX = 0x5F9B
DATA_MAX = 0x5ECD
MAX_B_CHUNK = 16
FRAME_LEN = 26
MARK_ADDR = 0xFF9D
MARK = b"ZCAL-R3"
RESYNC_S = 0.3  # тишина, после которой ЭБУ забывает недопринятую команду


class WrongFirmwareError(RuntimeError):
    """В ЭБУ не та прошивка, для которой написан клиент."""


def xor_sum(data: bytes) -> int:
    x = 0
    for b in data:
        x ^= b
    return x & 0xFF


def sum8(data: bytes) -> int:
    return sum(data) & 0xFF


def build_frame(payload: bytes) -> bytes:
    return payload + bytes([xor_sum(payload)])


def parse_int(s: str) -> int:
    return int(s, 0)


def check_range(addr: int, length: int = 1, max_len: int = 32, *, is_write: bool = False) -> None:
    if length < 1 or length > max_len:
        raise ValueError(f"Длина должна быть 1..{max_len}, получено {length}")
    end = addr + length - 1
    upper = DATA_MAX if is_write else RAM_READ_MAX
    if addr < RAM_MIN or end > upper:
        kind = "записи (LOCKED)" if is_write else "чтения"
        raise ValueError(f"Адрес 0x{addr:04X}..0x{end:04X} вне окна {kind} 0x{RAM_MIN:04X}..0x{upper:04X}")


def quiet(ser, gap: float = 0.1, limit: float = 5.0) -> None:
    """Дочитать всё, что ещё идёт от ЭБУ, до паузы gap секунд."""
    end = time.monotonic() + limit
    last = time.monotonic()
    while time.monotonic() < end and time.monotonic() - last < gap:
        if ser.read(256):
            last = time.monotonic()


def _send_frame(ser, frame: bytes, inter_byte_delay: float = 0.0) -> None:
    if inter_byte_delay <= 0:
        ser.write(frame)
        ser.flush()
        return
    for b in frame:
        ser.write(bytes([b]))
        ser.flush()
        time.sleep(inter_byte_delay)


def parse_5b_reply(buf: bytes | bytearray, addr: int, length: int) -> bytes | None:
    """Ищет валидный ответ 0x5B <lo> <hi> <len> <data..> <SUM8(pkt[1:-1])>."""
    want = 4 + length + 1
    idx = 0
    lo, hi = addr & 0xFF, (addr >> 8) & 0xFF
    while True:
        pos = buf.find(b"\x5b", idx)
        if pos == -1 or len(buf) - pos < want:
            return None
        pkt = bytes(buf[pos : pos + want])
        if (
            pkt[1] == lo
            and pkt[2] == hi
            and pkt[3] == length
            and sum8(pkt[1:-1]) == pkt[-1]
        ):
            return pkt[4:-1]
        idx = pos + 1


def decode_aa55_frame(frame: bytes) -> dict:
    """Разбор 26-байтного кадра AA 55 (0..25) от BOOTWIN_Q."""
    if len(frame) != FRAME_LEN or frame[0] != 0xAA or frame[1] != 0x55:
        raise ValueError("Ожидался 26-байтный кадр с заголовком AA 55")
    calc = sum8(frame[2:25])
    return {
        "sum8_ok": int(calc == frame[25]),
        "rpm_raw": int.from_bytes(frame[2:4], "little"),
        "maf_raw": int.from_bytes(frame[4:6], "little"),
        "maf_subst_r8c": int.from_bytes(frame[6:8], "little"),
        "ti_raw": int.from_bytes(frame[8:10], "little"),
        "maf_adc_raw": frame[10],
        "load_rd2": frame[11],
        "tps_rcb": frame[12],
        "ect_rd4": frame[13],
        "iat_rd0": frame[14],
        "vbatt_rd5": frame[15],
        "ign_rc8": frame[16],
        "inj_end_rd9": frame[17],
        "o2_integrator": int.from_bytes(frame[18:20], "little"),
        "flags_4006": frame[20],
        "flags_rc2": frame[21],
        "ram_bank_active": frame[22],
        "idle_valve_raw": frame[23],
        "idle_valve_pct": round(25.9 + 0.249 * frame[23], 1) if frame[2] or frame[3] else "",
        "o2_adc_raw": frame[24],
        "o2_volt": round(frame[24] * 0.005, 3),
        "sum8": frame[25],
        "raw_hex": frame.hex(" "),
    }


def extract_aa55_frames(buf: bytearray) -> tuple[list[bytes], int]:
    """Извлекает все полные 26-байтные кадры AA 55 из кольцевого буфера.

    Возвращает (список_кадров, число_отброшенных_битых_SUM8).
    """
    frames: list[bytes] = []
    bad = 0
    while True:
        pos = buf.find(b"\xaa\x55")
        if pos == -1:
            if len(buf) > 1:
                del buf[:-1]
            break
        if pos > 0:
            del buf[:pos]
        if len(buf) < FRAME_LEN:
            break
        cand = bytes(buf[:FRAME_LEN])
        if sum8(cand[2:25]) == cand[25]:
            frames.append(cand)
            del buf[:FRAME_LEN]
        else:
            bad += 1
            del buf[:1]
    return frames, bad


def enter_mode1(ser, window_ms: float = 0.0, period_ms: float = 20.0) -> int:
    """Отправляет триггер 0xA5 (однократно при window_ms=0 или серией в течение стартового окна)."""
    if window_ms <= 0:
        ser.write(b"\xa5")
        ser.flush()
        return 1
    sent = 0
    deadline = time.monotonic() + (window_ms / 1000.0)
    step = max(0.005, period_ms / 1000.0)
    while time.monotonic() < deadline:
        ser.write(b"\xa5")
        ser.flush()
        sent += 1
        time.sleep(step)
    return sent


def read_mem(ser, addr: int, length: int, timeout: float = 0.6, inter_byte_delay: float = 0.0, tries: int = 4) -> bytes:
    check_range(addr, length, max_len=32, is_write=False)
    return _read_raw(ser, addr, length, timeout, inter_byte_delay, tries)


def _read_raw(ser, addr: int, length: int, timeout: float, inter_byte_delay: float, tries: int) -> bytes:
    frame = build_frame(bytes([ord("R"), addr & 0xFF, (addr >> 8) & 0xFF, length]))
    for attempt in range(tries):
        if attempt:
            quiet(ser, RESYNC_S)
        ser.reset_input_buffer()
        _send_frame(ser, frame, inter_byte_delay=inter_byte_delay)
        deadline = time.monotonic() + timeout
        buf = bytearray()
        while time.monotonic() < deadline:
            chunk = ser.read(64)
            if chunk:
                buf.extend(chunk)
                data = parse_5b_reply(buf, addr, length)
                if data is not None:
                    return data
    raise TimeoutError(f"Не дождался ответа 0x5B для 0x{addr:04X} ({length} Б), попыток: {tries}")


def read_mark(ser, inter_byte_delay: float = 0.0) -> bytes:
    """Читает отметку версии из ПЗУ. Диапазон проверяется здесь, поэтому адрес вне карт допустим."""
    return _read_raw(ser, MARK_ADDR, len(MARK), 0.6, inter_byte_delay, 4)


def require_r3(ser, inter_byte_delay: float = 0.0) -> None:
    """Останавливает запись, если в ЭБУ не R3."""
    mark = read_mark(ser, inter_byte_delay)
    if mark != MARK:
        raise WrongFirmwareError(f"в ЭБУ не R3 (вместо отметки прочитано {mark.hex(' ')}), запись отменена")


def write_byte(
    ser,
    addr: int,
    val: int,
    verify: bool = True,
    retries: int = 15,
    inter_byte_delay: float = 0.0,
) -> int:
    check_range(addr, 1, max_len=1, is_write=True)
    if not (0 <= val <= 0xFF):
        raise ValueError(f"Байт должен быть 0..255, получено {val}")
    frame = build_frame(bytes([ord("W"), addr & 0xFF, (addr >> 8) & 0xFF, val]))
    for attempt in range(1, max(1, retries) + 1):
        if attempt > 1:
            quiet(ser, RESYNC_S)
        _send_frame(ser, frame, inter_byte_delay=inter_byte_delay)
        time.sleep(0.02)
        if not verify:
            return attempt
        try:
            if read_mem(ser, addr, 1, inter_byte_delay=inter_byte_delay)[0] == val:
                return attempt
        except TimeoutError:
            pass
    raise RuntimeError(f"Не удалось подтвердить запись 0x{addr:04X} = 0x{val:02X} за {retries} попыток")


def write_block(
    ser,
    addr: int,
    data: bytes,
    verify: bool = True,
    retries: int = 15,
    inter_byte_delay: float = 0.0,
) -> int:
    check_range(addr, len(data), max_len=MAX_B_CHUNK, is_write=True)
    frame = build_frame(bytes([ord("B"), addr & 0xFF, (addr >> 8) & 0xFF, len(data)]) + data)
    for attempt in range(1, max(1, retries) + 1):
        if attempt > 1:
            quiet(ser, RESYNC_S)
        _send_frame(ser, frame, inter_byte_delay=inter_byte_delay)
        time.sleep(0.03)
        if not verify:
            return attempt
        try:
            if read_mem(ser, addr, len(data), inter_byte_delay=inter_byte_delay) == data:
                return attempt
        except TimeoutError:
            pass
    raise RuntimeError(f"Не удалось подтвердить блок 0x{addr:04X} ({len(data)} Б) за {retries} попыток")


def set_mode(ser, mode: int, inter_byte_delay: float = 0.0) -> None:
    if mode not in (1, 2):
        raise ValueError("mode должен быть 1 (RAM) или 2 (ROM)")
    frame = build_frame(bytes([ord("C"), mode, 0x00]))
    _send_frame(ser, frame, inter_byte_delay=inter_byte_delay)
    time.sleep(0.05)


def backup_data(ser, out_path: pathlib.Path, inter_byte_delay: float = 0.0) -> int:
    buf = bytearray()
    addr = RAM_MIN
    while addr <= DATA_MAX:
        chunk_len = min(32, DATA_MAX - addr + 1)
        buf.extend(read_mem(ser, addr, chunk_len, inter_byte_delay=inter_byte_delay))
        addr += chunk_len
    out_path.write_bytes(bytes(buf))
    return len(buf)


def restore_data(
    ser,
    in_path: pathlib.Path,
    verify: bool = True,
    retries: int = 15,
    inter_byte_delay: float = 0.0,
) -> tuple[int, int]:
    raw = in_path.read_bytes()
    expected = DATA_MAX - RAM_MIN + 1
    if len(raw) != expected:
        raise ValueError(f"Ожидался бэкап ровно {expected} Б (0x5000..0x5ECD), получено {len(raw)} Б")
    total_tries = 0
    chunks = 0
    for off in range(0, expected, MAX_B_CHUNK):
        chunk = raw[off : off + MAX_B_CHUNK]
        total_tries += write_block(
            ser, RAM_MIN + off, chunk, verify=verify, retries=retries, inter_byte_delay=inter_byte_delay
        )
        chunks += 1
    return chunks, total_tries


def log_stream(ser, out_csv: pathlib.Path, seconds: float = 0.0, enter_first: bool = False, inter_byte_delay: float = 0.0) -> tuple[int, int]:
    if enter_first:
        enter_mode1(ser, window_ms=1500.0)
    quiet(ser)
    cols = [
        "t_rel_s",
        "rpm_raw",
        "maf_raw",
        "maf_subst_r8c",
        "ti_raw",
        "maf_adc_raw",
        "load_rd2",
        "tps_rcb",
        "ect_rd4",
        "iat_rd0",
        "vbatt_rd5",
        "ign_rc8",
        "inj_end_rd9",
        "o2_integrator",
        "flags_4006",
        "flags_rc2",
        "ram_bank_active",
        "idle_valve_raw",
        "idle_valve_pct",
        "o2_adc_raw",
        "o2_volt",
        "sum8",
        "raw_hex",
    ]
    buf = bytearray()
    t0 = time.monotonic()
    last_stat = t0
    good_total = 0
    bad_total = 0
    deadline = (t0 + seconds) if seconds > 0 else None
    ask = build_frame(bytes([ord("C"), 3, 8]))
    left, last_rx = 0, 0.0
    with out_csv.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        try:
            while deadline is None or time.monotonic() < deadline:
                if left <= 0 or time.monotonic() - last_rx > RESYNC_S:
                    del buf[:]
                    _send_frame(ser, ask, inter_byte_delay=inter_byte_delay)
                    left, last_rx = 8, time.monotonic()
                chunk = ser.read(32)
                if chunk:
                    last_rx = time.monotonic()
                    buf.extend(chunk)
                    frames, bad = extract_aa55_frames(buf)
                    bad_total += bad
                    left -= len(frames)
                    now = time.monotonic()
                    for fr in frames:
                        row = decode_aa55_frame(fr)
                        row.pop("sum8_ok", None)
                        row["t_rel_s"] = f"{now - t0:.4f}"
                        w.writerow(row)
                        good_total += 1
                    if frames:
                        fh.flush()
                    if left <= 0:
                        time.sleep(0.01)
                now = time.monotonic()
                if now - last_stat >= 1.0:
                    fps = good_total / max(1e-6, now - t0)
                    print(f"[{now - t0:6.1f}s] frames={good_total} bad_sum8={bad_total} avg_fps={fps:.1f}", flush=True)
                    last_stat = now
        except KeyboardInterrupt:
            pass
    return good_total, bad_total


def main() -> int:
    ap = argparse.ArgumentParser(description="Клиент Motronic M3.1 ZERO_CAL_R3 (2400/14400 8N1)")
    ap.add_argument("--port", required=True, help="COM-порт, например COM3 или /dev/ttyUSB0")
    ap.add_argument("--baud", type=int, default=2400, help="2400 (по умолчанию) или 14400 — как в прошитом файле")
    ap.add_argument("--retries", type=int, default=15, help="Повторы записи при потере кадра (по умолчанию 15)")
    ap.add_argument("--byte-delay-ms", type=float, default=None, help="Пауза между байтами, мс (0 на 2400, 4 на 14400)")
    ap.add_argument("--no-verify", action="store_true", help="Не перечитывать через R после записи")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_en = sub.add_parser("enter", help="Отправить 0xA5 для входа в онлайн-режим MODE_1")
    p_en.add_argument("--window-ms", type=float, default=500.0, help="Если >0, слать 0xA5 серией в течение N мс")

    sub.add_parser("version", help="Прочитать отметку версии прошивки")

    p_lg = sub.add_parser("log", help="Писать 26-байтный поток AA 55 (SUM8) в CSV")
    p_lg.add_argument("file", type=pathlib.Path)
    p_lg.add_argument("--seconds", type=float, default=0.0, help="Длительность записи (0 = до Ctrl+C)")
    p_lg.add_argument("--enter", action="store_true", help="Сначала отправить 0xA5")

    p_r = sub.add_parser("read", help="Прочитать 1..32 байт из RAM (0x5000..0x5F9B)")
    p_r.add_argument("addr", type=parse_int)
    p_r.add_argument("length", type=parse_int)

    p_w = sub.add_parser("write", help="Записать 1 байт в RAM (0x5000..0x5ECD)")
    p_w.add_argument("addr", type=parse_int)
    p_w.add_argument("value", type=parse_int)

    p_b = sub.add_parser("write-block", help="Записать 1..16 байт (hex) в RAM (0x5000..0x5ECD)")
    p_b.add_argument("addr", type=parse_int)
    p_b.add_argument("hexdata", help="До 16 байт, например: 11223344")

    p_m = sub.add_parser("mode", help="Переключить банк: 1=RAM, 2=ROM")
    p_m.add_argument("mode", type=int, choices=[1, 2])

    p_bk = sub.add_parser("backup", help="Сохранить окно RAM 0x5000..0x5ECD (3790 Б) в файл")
    p_bk.add_argument("file", type=pathlib.Path)

    p_rs = sub.add_parser("restore", help="Восстановить 0x5000..0x5ECD (3790 Б) из файла")
    p_rs.add_argument("file", type=pathlib.Path)

    args = ap.parse_args()
    if args.byte_delay_ms is None:
        args.byte_delay_ms = 0.0 if args.baud <= 2400 else 4.0
    delay = max(0.0, args.byte_delay_ms / 1000.0)
    try:
        import serial
    except ImportError:
        print("Установите pyserial: pip install pyserial", file=sys.stderr)
        return 2

    with serial.Serial(args.port, args.baud, bytesize=8, parity="N", stopbits=1, timeout=0.05) as ser:
        if args.cmd in ("log", "write", "write-block", "mode", "restore"):
            if args.cmd == "log" and args.enter:
                enter_mode1(ser, window_ms=500.0)
                quiet(ser)
            try:
                require_r3(ser, delay)
            except TimeoutError:
                print("СТОП: ЭБУ не отвечает. Сначала выполните enter при включённом зажигании.", file=sys.stderr)
                return 1
            except WrongFirmwareError as exc:
                print(f"СТОП: {exc}", file=sys.stderr)
                return 1
        if args.cmd == "enter":
            enter_mode1(ser, window_ms=args.window_ms)
            quiet(ser)
            try:
                mark = read_mark(ser, delay)
            except TimeoutError as exc:
                print(f"НЕТ ОТВЕТА: онлайн не включился ({exc})", file=sys.stderr)
                return 1
            if mark != MARK:
                print(f"ВНИМАНИЕ: ЭБУ отвечает, но это не R3 (прочитано {mark.hex(' ')}). Записи не будет.", file=sys.stderr)
                return 1
            print("OK: онлайн включён, прошивка R3")
        elif args.cmd == "version":
            try:
                mark = read_mark(ser, delay)
            except TimeoutError:
                print("ЭБУ не отвечает. Сначала выполните enter при включённом зажигании.", file=sys.stderr)
                return 1
            print("OK: прошивка R3" if mark == MARK else f"Не R3: прочитано {mark.hex(' ')}")
        elif args.cmd == "log":
            good, bad = log_stream(ser, args.file, seconds=args.seconds, enter_first=False, inter_byte_delay=delay)
            print(f"OK: сохранено {good} кадров (bad_sum8={bad}) -> {args.file}")
        elif args.cmd == "read":
            data = read_mem(ser, args.addr, args.length, inter_byte_delay=delay)
            print(f"0x{args.addr:04X} ({len(data)} B): " + " ".join(f"{b:02x}" for b in data))
        elif args.cmd == "write":
            n = write_byte(
                ser, args.addr, args.value, verify=not args.no_verify, retries=args.retries, inter_byte_delay=delay
            )
            print(f"OK (попыток={n}): 0x{args.addr:04X} = 0x{args.value:02X}")
        elif args.cmd == "write-block":
            raw = bytes.fromhex(args.hexdata.replace(" ", ""))
            n = write_block(
                ser, args.addr, raw, verify=not args.no_verify, retries=args.retries, inter_byte_delay=delay
            )
            print(f"OK (попыток={n}): 0x{args.addr:04X} ({len(raw)} B) = " + " ".join(f"{b:02x}" for b in raw))
        elif args.cmd == "mode":
            set_mode(ser, args.mode, inter_byte_delay=delay)
            print(f"OK: C mode={args.mode}")
        elif args.cmd == "backup":
            n = backup_data(ser, args.file, inter_byte_delay=delay)
            print(f"OK: сохранено {n} Б (0x5000..0x5ECD) -> {args.file}")
        elif args.cmd == "restore":
            chunks, tries = restore_data(
                ser, args.file, verify=not args.no_verify, retries=args.retries, inter_byte_delay=delay
            )
            print(f"OK: восстановлено {chunks} чанков (всего попыток={tries}) из {args.file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
