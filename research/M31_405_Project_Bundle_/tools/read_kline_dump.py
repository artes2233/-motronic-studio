import argparse
import hashlib
import sys
import time
import serial


SYNC_START = b"\xAA\x55"
SYNC_END = b"\x55\xAA"
ROM_SIZE = 8192


def read_dump(port: str, baud: int, output_path: str, timeout: float) -> None:
    print(f"Открытие порта {port} ({baud} 8N1)...")
    with serial.Serial(port=port, baudrate=baud, bytesize=8, parity="N", stopbits=1, timeout=0.5) as ser:
        ser.reset_input_buffer()
        print("Ожидание заголовка AA 55 (подайте питание на ЭБУ)...")

        window = bytearray()
        while True:
            b = ser.read(1)
            if not b:
                continue
            window += b
            if len(window) > 2:
                del window[0]
            if bytes(window) == SYNC_START:
                print("Найден заголовок AA 55! Чтение 8192 байт...")
                break

        rom_data = bytearray()
        last_report = time.time()
        start_time = last_report

        while len(rom_data) < ROM_SIZE:
            chunk = ser.read(min(256, ROM_SIZE - len(rom_data)))
            if chunk:
                rom_data.extend(chunk)
                now = time.time()
                if now - last_report >= 0.5 or len(rom_data) == ROM_SIZE:
                    pct = len(rom_data) * 100 // ROM_SIZE
                    print(f"\rПрочитано: {len(rom_data)}/{ROM_SIZE} байт ({pct}%)", end="", flush=True)
                    last_report = now
            else:
                if time.time() - start_time > timeout:
                    print(f"\nТаймаут: получено только {len(rom_data)} из {ROM_SIZE} байт.")
                    sys.exit(1)

        print()
        trailer = ser.read(2)
        if trailer == SYNC_END:
            print("Контрольный маркер конца 55 AA подтверждён.")
        else:
            print(f"Предупреждение: ожидался маркер 55 AA, получено {trailer.hex(' ').upper()!r}.")

    with open(output_path, "wb") as f:
        f.write(rom_data)

    md5 = hashlib.md5(rom_data).hexdigest()
    print(f"Дамп сохранён в: {output_path}")
    print(f"MD5: {md5}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Чтение дампа внутренней ROM Motronic M3.1 через VAG KKL (9600 бод).")
    parser.add_argument("port", help="COM-порт адаптера (например, COM3 или /dev/ttyUSB0)")
    parser.add_argument("-b", "--baud", type=int, default=9600, help="Скорость (по умолчанию 9600)")
    parser.add_argument("-o", "--output", default="m31_405_internal_rom.bin", help="Имя выходного файла")
    parser.add_argument("-t", "--timeout", type=float, default=20.0, help="Общий таймаут ожидания (сек)")
    args = parser.parse_args()

    read_dump(args.port, args.baud, args.output, args.timeout)


if __name__ == "__main__":
    main()
