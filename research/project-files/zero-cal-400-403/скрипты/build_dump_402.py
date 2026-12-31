#!/usr/bin/env python3
"""Прошивка для снятия масочного ПЗУ (2000..3FFF) процессора блока 0 261 200 402.
Запуск: python3 build_dump_402.py <сток 402, .bin 32 или 64 КБ> <результат.bin>   (рядом нужен build_zero_cal_m31.py)
После включения зажигания блок проходит заводскую настройку портов, а затем вместо запуска мотора без конца передаёт
кадры на 2400 8N1: AA 55, старший и младший байт адреса, 32 байта памяти, сумма (мл, ст) адреса и данных."""
import sys
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent / 'zc')]
from build_zero_cal_m31 import assemble, word, lo, hi

ASM = """
.block DUMP
    LDB R0E,#4D             ; 12 МГц / 64 / 78 = 2404 бод
    LDB R0E,#80
    LDB R11,#01             ; режим 1: 8N1, только передача
    LD R1E,4FF2             ; после неожиданного сброса продолжаем с того же блока, а не сначала
    LD R1C,4FF0
    CMP R1E,#A55A
    JNE FIRST
    CMP R1C,#2000
    JNC FIRST
    CMP R1C,#4000
    JC FIRST
    LD R1E,R1C
    AND R1E,#001F
    JE FRAME
FIRST:
    LD R1C,#2000
FRAME:
    ST R1C,4FF0
    LD R1E,#A55A
    ST R1E,4FF2
    LDB R20,#AA
    LCALL SEND
    LDB R20,#55
    LCALL SEND
    LD R22,R00              ; сумма
    LDB R20,R1D
    LCALL SEND
    LDB R20,R1C
    LCALL SEND
    LDB R24,#20
DATA:
    LDB R20,[R1C]+
    LCALL SEND
    DJNZ R24,DATA
    LD R26,R22
    LDB R20,R26
    LCALL SEND
    LDB R20,R27
    LCALL SEND
    CMP R1C,#4000
    JNE FRAME
    SJMP FIRST
SEND:
    LDB R21,R00
    ADD R22,R20
    LDB R25,R11             ; чтение гасит прежний признак «передано»
    LDB R07,R20
WAIT:
    LDB R0A,#1E             ; сторожевой таймер
    LDB R0A,#E1
    LDB R25,R11
    JBC R25.5,WAIT
    RET
"""
def main():
    if len(sys.argv) != 3: sys.exit(__doc__)
    d = bytearray(Path(sys.argv[1]).read_bytes())
    if len(d) == 65536 and d[:32768] == d[32768:]: d = d[:32768]
    if len(d) != 32768 or word(d, 0xFFFA) != 0x6521: sys.exit('Нужен образ 402: слово по FFFA должно быть 6521')
    if sum(d[:0x6B00]) & 0xFFFF != word(d, 0xFFFC): sys.exit('Не сходится сумма кода')
    at = 0x86C0                                         # здесь заводская настройка портов закончена, прерывания ещё закрыты
    if d[at - 0x8000:at - 0x7FFD] != bytes.fromhex('e784b3'): sys.exit(f'По {at:04X} не тот код: {d[at-0x8000:at-0x7FFD].hex()}')
    out, _, used = assemble(ASM, {}, {'DUMP': (0xFEE2, 0xFFBA)})
    assert set(d[0x7EE2:0x7FBA]) == {255}
    for a, b in out.items(): d[a - 0x8000] = b
    o = 0xFEE2 - at - 3; d[at - 0x8000:at - 0x7FFD] = bytes([0xE7, lo(o), hi(o)])
    s = sum(d[:0x6B00]) & 0xFFFF; d[0x7FFC:0x7FFE] = bytes([lo(s), hi(s)])
    Path(sys.argv[2]).write_bytes(d); print('Готово:', sys.argv[2], 'занято', used['DUMP'][0], 'байт')
if __name__ == '__main__': main()
