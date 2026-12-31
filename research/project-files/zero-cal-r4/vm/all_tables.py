#!/usr/bin/env python3
"""Каждая таблица списка: записать по линии другие значения, прочитать назад, сверить всю копию калибровок.
Запуск: all_tables.py <vm> <mask.bin> <патч.bin> <карты.json> <бод>"""
import json, sys
vm, mask, p144, maps, baud = sys.argv[1:6]; sys.argv = ['x', vm, mask, p144, p144, p144, 'нет', baud]
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from suite import Ecu
img = open(p144, 'rb').read(); M = json.load(open(maps)); be = lambda o: img[o] << 8 | img[o + 1]
want = bytearray(img[0x6A00:be(0x7DDC) - 0x8000]); e = Ecu(p144, int(sys.argv[7])); e.run(20); e.enter(); fail = []
for m in M:
    a = int(m['адрес_ПЗУ'], 16); d = bytes(v ^ 1 for v in img[a - 0x8000:a - 0x8000 + m['байт']])
    if not e.table(a, d): fail.append(m['id'])
    want[a - 0xEA00:a - 0xEA00 + len(d)] = d
got = b''.join(e.read(0x5000 + i, min(32, len(want) - i)) for i in range(0, len(want), 32)); e.bye()
print('ИТОГ' if not fail and got == want else 'СБОЙ', 'таблиц', len(M), 'не записались', fail, 'вся копия', len(want), 'байт', 'совпала' if got == want else 'НЕ совпала', 'повторов', e.retries)
