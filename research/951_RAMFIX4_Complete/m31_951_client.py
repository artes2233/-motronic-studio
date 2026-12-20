#!/usr/bin/env python3
"""CLI client for BMW Motronic M3.1 (0 261 200 405) 951_Full_Online_B25_RAMFIX4.bin.

Protocol (14400 8N1, XOR checksum over preceding bytes):
  W <lo> <hi> <val> <xor>          - write 1 byte to RAM 0x5000..0x5F9B (0x5ECE..0x5F95 guarded)
  B <lo> <hi> <len> <data..> <xor> - write 1..16 bytes to RAM (16 tested OK, 32 rejected)
  R <lo> <hi> <len> <xor>          - read 1..32 bytes (reply: 0x5B <lo> <hi> <len> <data..> <xor>)
  C <mode> 0x00 <xor>              - mode=1 RAM (0x5000/0x50FE/0x51FA/0x5ECE),
                                     mode=2 ROM (0xEA00/0xEAFE/0xEBFA/0xF8CE)

Safe data area (tables, scalars, MAF curve 0x51FC..0x53FB, 99 maps 0x550D..0x5ECD):
  0x5000..0x5ECD (3790 B). Relocated 99-map pointer directory lives at 0x5ECE..0x5F95 (200 B)
  and is protected against accidental overwrite by default.
"""
import argparse
import pathlib
import sys
import time

RAM_MIN = 0x5000
RAM_MAX = 0x5F9B
DATA_MAX = 0x5ECD
DIR_MIN = 0x5ECE
DIR_MAX = 0x5F95
MAX_B_CHUNK = 16


def xor_sum(data: bytes) -> int:
    x = 0
    for b in data:
        x ^= b
    return x


def build_frame(payload: bytes) -> bytes:
    return payload + bytes([xor_sum(payload)])


def parse_int(s: str) -> int:
    return int(s, 0)


def check_range(addr: int, length: int = 1, max_len: int = 32, *, is_write: bool = False, allow_dir: bool = False) -> None:
    if length < 1 or length > max_len:
        raise ValueError(f"Длина должна быть 1..{max_len}, получено {length}")
    end = addr + length - 1
    if addr < RAM_MIN or end > RAM_MAX:
        raise ValueError(f"Адрес 0x{addr:04X}..0x{end:04X} вне окна RAM 0x{RAM_MIN:04X}..0x{RAM_MAX:04X}")
    if is_write and not allow_dir and not (end < DIR_MIN or addr > DIR_MAX):
        raise ValueError(
            f"Запись в 0x{addr:04X}..0x{end:04X} задевает каталог указателей R6E (0x{DIR_MIN:04X}..0x{DIR_MAX:04X}). "
            "Используйте 0x5000..0x5ECD или --allow-dir, если точно знаете, что делаете."
        )


def _send_frame(ser, frame: bytes, inter_byte_delay: float = 0.001) -> None:
    if inter_byte_delay <= 0:
        ser.write(frame)
        ser.flush()
        return
    for b in frame:
        ser.write(bytes([b]))
        ser.flush()
        time.sleep(inter_byte_delay)


def read_mem(ser, addr: int, length: int, timeout: float = 0.8, inter_byte_delay: float = 0.001) -> bytes:
    check_range(addr, length, max_len=32, is_write=False)
    frame = build_frame(bytes([ord("R"), addr & 0xFF, (addr >> 8) & 0xFF, length]))
    ser.reset_input_buffer()
    _send_frame(ser, frame, inter_byte_delay=inter_byte_delay)
    deadline = time.monotonic() + timeout
    buf = bytearray()
    want = 4 + length + 1
    while time.monotonic() < deadline:
        chunk = ser.read(64)
        if chunk:
            buf.extend(chunk)
            idx = 0
            while True:
                pos = buf.find(b"\x5b", idx)
                if pos == -1 or len(buf) - pos < want:
                    break
                pkt = bytes(buf[pos : pos + want])
                if (
                    pkt[1] == (addr & 0xFF)
                    and pkt[2] == ((addr >> 8) & 0xFF)
                    and pkt[3] == length
                    and xor_sum(pkt[:-1]) == pkt[-1]
                ):
                    return pkt[4:-1]
                idx = pos + 1
    raise TimeoutError(f"Не дождался корректного ответа 0x5B для 0x{addr:04X} ({length} Б)")


def write_byte(
    ser,
    addr: int,
    val: int,
    verify: bool = True,
    retries: int = 15,
    inter_byte_delay: float = 0.001,
    allow_dir: bool = False,
) -> int:
    check_range(addr, 1, max_len=1, is_write=True, allow_dir=allow_dir)
    if not (0 <= val <= 0xFF):
        raise ValueError(f"Байт должен быть 0..255, получено {val}")
    frame = build_frame(bytes([ord("W"), addr & 0xFF, (addr >> 8) & 0xFF, val]))
    for attempt in range(1, max(1, retries) + 1):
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
    inter_byte_delay: float = 0.001,
    allow_dir: bool = False,
) -> int:
    check_range(addr, len(data), max_len=MAX_B_CHUNK, is_write=True, allow_dir=allow_dir)
    frame = build_frame(bytes([ord("B"), addr & 0xFF, (addr >> 8) & 0xFF, len(data)]) + data)
    for attempt in range(1, max(1, retries) + 1):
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


def set_mode(ser, mode: int, inter_byte_delay: float = 0.001) -> None:
    if mode not in (1, 2):
        raise ValueError("mode должен быть 1 (RAM) или 2 (ROM)")
    frame = build_frame(bytes([ord("C"), mode, 0x00]))
    _send_frame(ser, frame, inter_byte_delay=inter_byte_delay)
    time.sleep(0.05)


def backup_data(ser, out_path: pathlib.Path, inter_byte_delay: float = 0.001) -> int:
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
    inter_byte_delay: float = 0.001,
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


def main() -> int:
    ap = argparse.ArgumentParser(description="Клиент Motronic M3.1 951 RAMFIX4 (14400 8N1)")
    ap.add_argument("--port", required=True, help="COM-порт, например COM3 или /dev/ttyUSB0")
    ap.add_argument("--baud", type=int, default=14400, help="Скорость (по умолчанию 14400)")
    ap.add_argument("--retries", type=int, default=15, help="Повторы записи при потере кадра (по умолчанию 15)")
    ap.add_argument("--byte-delay-ms", type=float, default=1.0, help="Пауза между байтами в мс (по умолчанию 1.0)")
    ap.add_argument("--no-verify", action="store_true", help="Не перечитывать через R после записи")
    ap.add_argument("--allow-dir", action="store_true", help="Разрешить запись в каталог указателей 0x5ECE..0x5F95")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_r = sub.add_parser("read", help="Прочитать 1..32 байт из RAM")
    p_r.add_argument("addr", type=parse_int)
    p_r.add_argument("length", type=parse_int)

    p_w = sub.add_parser("write", help="Записать 1 байт в RAM")
    p_w.add_argument("addr", type=parse_int)
    p_w.add_argument("value", type=parse_int)

    p_b = sub.add_parser("write-block", help="Записать 1..16 байт (hex) в RAM")
    p_b.add_argument("addr", type=parse_int)
    p_b.add_argument("hexdata", help="До 16 байт, например: 11223344")

    p_m = sub.add_parser("mode", help="Переключить банк: 1=RAM, 2=ROM")
    p_m.add_argument("mode", type=int, choices=[1, 2])

    p_bk = sub.add_parser("backup", help="Сохранить безопасное окно RAM 0x5000..0x5ECD (3790 Б) в файл")
    p_bk.add_argument("file", type=pathlib.Path)

    p_rs = sub.add_parser("restore", help="Восстановить 0x5000..0x5ECD (3790 Б) из файла")
    p_rs.add_argument("file", type=pathlib.Path)

    args = ap.parse_args()
    delay = max(0.0, args.byte_delay_ms / 1000.0)
    try:
        import serial
    except ImportError:
        print("Установите pyserial: pip install pyserial", file=sys.stderr)
        return 2

    with serial.Serial(args.port, args.baud, bytesize=8, parity="N", stopbits=1, timeout=0.05) as ser:
        if args.cmd == "read":
            data = read_mem(ser, args.addr, args.length, inter_byte_delay=delay)
            print(f"0x{args.addr:04X} ({len(data)} B): " + " ".join(f"{b:02x}" for b in data))
        elif args.cmd == "write":
            n = write_byte(
                ser, args.addr, args.value, verify=not args.no_verify, retries=args.retries,
                inter_byte_delay=delay, allow_dir=args.allow_dir,
            )
            print(f"OK (попыток={n}): 0x{args.addr:04X} = 0x{args.value:02X}")
        elif args.cmd == "write-block":
            raw = bytes.fromhex(args.hexdata.replace(" ", ""))
            n = write_block(
                ser, args.addr, raw, verify=not args.no_verify, retries=args.retries,
                inter_byte_delay=delay, allow_dir=args.allow_dir,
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
