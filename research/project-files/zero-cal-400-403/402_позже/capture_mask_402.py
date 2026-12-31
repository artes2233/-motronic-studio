#!/usr/bin/env python3
"""Приём масочного ПЗУ блока 402 от прошивки 402_dump_2400.bin через K-line.
Запуск:  python3 capture_mask_402.py COM5 [mask402.bin]        (нужен pyserial: pip install pyserial)
Или из готовой записи любого терминала (2400 8N1, двоичный вид):  python3 capture_mask_402.py запись.bin [mask402.bin]
Кадры можно ловить с любого места и в несколько включений: недостающие блоки придут на следующем круге (круг около 41 с)."""
import os, sys, time
BASE, SIZE, N, WANT = 0x2000, 0x2000, 32, 0x6521

def frames(buf):
    """Достаёт из buf целые верные кадры, возвращает [(адрес, данные)] и укорачивает buf."""
    got = []; i = 0
    while i + N + 6 <= len(buf):
        f = buf[i:i + N + 6]; a = f[2] << 8 | f[3]
        if f[0] == 0xAA and f[1] == 0x55 and BASE <= a < BASE + SIZE and a % N == 0 and sum(f[2:-2]) & 0xFFFF == f[-2] | f[-1] << 8:
            got.append((a, bytes(f[4:-2]))); i += N + 6
        else: i += 1
    del buf[:i]; return got

def main():
    if len(sys.argv) < 2: sys.exit(__doc__)
    src = sys.argv[1]; out = sys.argv[2] if len(sys.argv) > 2 else 'mask402.bin'
    if os.path.isfile(src): f = open(src, 'rb'); live = False
    else:
        import serial
        f = serial.Serial(src, 2400, timeout=0.5); live = True
    have, clash, buf, t0 = {}, 0, bytearray(), time.time()
    while len(have) < SIZE // N:
        x = f.read(64 if live else 1 << 20)
        if not x and not live: break
        if live and time.time() - t0 > 300: print('\nЗа 5 минут собрано не всё'); break
        buf += x
        for a, d in frames(buf):
            clash += have.get(a, d) != d; have[a] = d
        print(f'\rблоков {len(have)} из {SIZE // N}', end='', flush=True)
    print()
    if clash: print(f'Внимание: {clash} раз блок с тем же адресом пришёл другим')
    lost = [f'{a:04X}' for a in range(BASE, BASE + SIZE, N) if a not in have]
    if lost: sys.exit(f'Не хватает блоков: {len(lost)}, первые: {" ".join(lost[:8])}. Файл не записан.')
    m = b''.join(have[a] for a in sorted(have)); s = sum(m[0x80:]) & 0xFFFF
    open(out, 'wb').write(m)
    print(f'Записано {out}, сумма 2080..3FFF = {s:04X}')
    if s == WANT: print('Совпала с 6521 из заводской прошивки 402: дамп верный')
    elif s == 0x5089: print('Это масочное ПЗУ блока 405 (5089), а не 402'); sys.exit(2)
    else: print('Не совпала с 6521: проверьте, что чтение дало разные данные, а не FF, и пришлите файл'); sys.exit(2)
if __name__ == '__main__': main()
