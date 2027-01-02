#!/usr/bin/env python3
"""Build blocks.json: the other Motronic programs the app can open, with their maps in the same shape as maps.json.

Addresses, sizes and axes come from the owner's map lists (docs/blocks) and are checked here against the reference images
(firmware/blocks). Names come from, in this order:
  vm    - the owner changed the table on the virtual ECU of this very block and saw the matching effect;
  sister- published names of M3.3.1 (github.com/NomecOne/BMW-DME-M3.3.1) or of an XDF for this block;
  twin  - the same table of 7951: the lists run in the same order, with the same axes and often the same numbers;
  xdf   - a title from a TunerPro definition of this block that somebody else wrote, not tried;
  code  - read in the program of this block (what the number is used for), not tried on the bench;
  none  - purpose unknown: shown as "Таблица" with its axes, never guessed.
"""
import json, pathlib, re
import live41, names33 as N33, names40 as N40, names41 as N41, names41_3 as N413, names4x as N4X, names17 as N17, namesbms as NB, names_m52 as N52, names_me72 as N72, names_ms45 as N45
root = pathlib.Path(__file__).resolve().parents[3]
here = pathlib.Path(__file__).parent
base = {m['id']: m for m in json.load(open(here/'maps.json', encoding='utf-8'))}
lst40 = json.load(open(root/'docs/blocks/axes_ms40.json', encoding='utf-8'))
lst = lambda n: json.load(open(root/'docs/blocks'/f'maps_{n}.json', encoding='utf-8'))
img = lambda n: (root/'firmware/blocks'/f'{n}.bin').read_bytes()
w = lambda d, a: d[a] | d[a+1] << 8
FUEL, IGN, IDLE, SENS, KNOCK, VAN, GEAR, REST = 'Топливо', 'Зажигание', 'Холостой ход', 'Датчики и нагрузка', 'Детонация', 'VANOS', 'АКПП, ASC и вентиляция бака', 'Назначение неизвестно'
LAM = 'Лямбда-зонд'
S = lambda k, unit, dec=0, b=0: dict(k=k, b=b, unit=unit, dec=dec)
KMH = S(1.156, 'км/ч') # BMW's own factor for this cell (table of the DME31 tester); 175 and 190 of the US programs then are their 202 and 220 km/h limits
MUL, DEG60, RPM10 = S(1/128, '×', 2), S(.75, '°', 1, -45), S(10, 'об/мин')
MAIN = [27, 26, 25, 9, 204, 102, 101, 58, 57, 55, 91, 88, 15, 22, 28, 100]
ONE = lambda: [dict(var='-', raw=[0])]
# Every working cell of the 80C196KB programs sits three bytes higher than in 7951; throttle and air flow are swapped.
CELL = {'D0': 'CD', 'D5': 'D2', 'D3': 'D0', 'D7': 'D4', 'CC': 'CB', 'CE': 'C9', 'D8': 'D5', 'D6': 'D3', 'D2': 'CF', 'D9': 'D6', 'D4': 'D1', 'CB': 'CA', 'D1': '1C', '27': '27'}
WHAT = {'CD': 'обороты', 'D2': 'нагрузка', 'D0': 'температура воздуха', 'D4': 'температура мотора', 'CB': 'дроссель', 'C9': 'расход воздуха', 'D5': 'напряжение', 'D3': 'нагрузка без сглаживания',
        'CF': 'падение оборотов', 'D6': 'циклы', 'D1': 'время после горячего пуска', 'CA': 'потенциометр CO', '1C': 'разница с целью', '27': 'напряжение датчика'}

def steps(d, at):
    """Axis in front of a table: cell, count, steps; a point is 256 minus the steps from it to the end."""
    n, s, raw = d[at+1], 0, []
    assert 1 <= n <= 32, hex(at)
    for i in range(n-1, -1, -1): s += d[at+2+i]; raw.insert(0, 256-s & 255)
    assert s <= 256, hex(at)
    return dict(var='%02X' % d[at], at=at+2, raw=raw), at+2+n

def entry(i, addr, n, m, bits, axes, title, group, main, proof, scale, note, **kw):
    return dict(id=i, addr=addr, rows=n, cols=m, bits=bits, axes=axes, title=title, group=group, main=bool(main), proof=proof, scale=scale, note=note, **kw)

# ---------------------------------------------------------------- 32 KB: 400 and 403, the same platform as 7951
def m31(name, dirat, curves):
    d, out = img(name), []
    for x in lst(name):
        b = base[x['id']]
        proof, note = 'twin' if b['proof'] == 'bench' else b['proof'], b['note']
        if x['id'] <= 99:
            at = w(d, dirat + 2*x['номер_в_таблице_указателей']) - 0x8000
            assert at + 0x8000 == int(x['адрес_карты'], 16), x['id']
            axes = []
            for _ in b['axes']: a, at = steps(d, at); axes.append(a)
            assert [a['var'] for a in axes] == [a['var'] for a in b['axes']], (name, x['id'], axes)
            n, m = len(axes[0]['raw']), len(axes[1]['raw']) if len(axes) > 1 else 1
        else:
            at, n, m, axes = int(x['адрес_карты'], 16) - 0x8000, b['rows'], b['cols'], b['axes']
        out.append(entry(x['id'], at, n, m, b['bits'], axes, b['title'], b['group'], b['main'], proof, b['scale'], note))
    # 1-51: the code of all three versions reads the constants at the same addresses (checked by aligning the disassembly)
    # The 400 does not watch the coils: 6BF4-6BF7 are missing and the tail lies four bytes lower. The lists of tables lie elsewhere in both.
    for i, b in base.items():
        if i <= 200 or i in (500, 501) or name == '400' and 477 <= i <= 480: continue
        out.append({**b, 'proof': 'twin' if b['proof'] == 'bench' else b['proof'], 'addr': b['addr'] - (4 if name == '400' and 481 <= i <= 502 else 0)})
    return sorted(out, key=lambda m: (MAIN.index(m['id']) if m['id'] in MAIN else 999, m['id']))

# ---------------------------------------------------------------- 64 KB: 413, 413 M3, 404
P = ('VANOS выключен', 'VANOS включён')
PHASE = 'Когда в цикле открывается форсунка, а не сколько она льёт. Число уходит прямо в микросхему форсунок. Одна единица, вероятно, 2,8° коленвала. На количество топлива и на VANOS не влияет.'
KX = 'Роль прочитана в коде авторами описания для TunerPro (ноябрь 2026).'
KB = 'Роль прочитана в коде автором разбора BROtronic (декабрь 2026).' # only the facts were taken, the project gives no licence for its text
BLIP = 'Действует, пока клапан холостого хода неисправен. ' + KB
OWN = { # 413 pointer number: title, group, main, proof, scale, note
 # 4-16 were called fuel at cranking and "drive time of VANOS" after an older description. On the bench they move only byte 3 of the packet to the injector chip (1464), VANOS and the fuel stay.
 2: ('Пуск: самый первый впрыск', 'Пуск и прогрев', 0, 'xdf', S(.75, 'мс', 2), 'Длина первого впрыска при включении, до обычной работы форсунок. 0 = не впрыскивать. ' + KB),
 66: ('Прогрев катализатора: топливо, поправка по времени', 'Пуск и прогрев', 0, 'xdf', S(100/256, '%', 0), 'Множитель топлива прогрева, меньше 100% = беднее. ' + KB),
 80: ('Клапан ХХ: как быстро прикрывать после пуска', IDLE, 0, 'xdf', S(100/256, '%', 1), 'Доля разницы за один шаг, больше число = быстрее. ' + KB),
 82: ('Клапан ХХ: как быстро прикрывать', IDLE, 0, 'xdf', S(100/256, '%', 1), 'Доля разницы за один шаг, больше число = быстрее. ' + KB),
 86: ('Горячий пуск: добавка к расходу воздуха', SENS, 0, 'xdf', S(100/256, '%', 0), 'После стоянки с горячим мотором ЭБУ прибавляет столько к показаниям расходомера, потом добавка уходит. ' + KB),
 88: ('Горячий пуск: как быстро уходит добавка, по расходу', SENS, 0, 'xdf', None, KB), 90: ('Горячий пуск: как быстро уходит добавка, по её величине', SENS, 0, 'xdf', None, KB),
 130: ('Сброс газа: нагрузка для отключения топлива, газ приоткрыт', FUEL, 0, 'xdf', base[8]['scale'], 'Топливо отключается при нагрузке не больше этой. При полностью отпущенной педали таблица не участвует: на виртуальном ЭБУ нули в ней ничего не изменили. ' + KB),
 182: ('АКПП: предел угла при переключении, обороты не растут', GEAR, 0, 'xdf', S(.75, '°', 1), 'На сколько угол должен отстать от карты, пока коробка просит снизить момент. ' + KB),
 184: ('АКПП: предел угла при переключении, обороты растут', GEAR, 0, 'xdf', S(.75, '°', 1), 'На сколько угол должен отстать от карты, пока коробка просит снизить момент. ' + KB),
 190: ('ASC: предел угла по запросу', GEAR, 0, 'xdf', S(.75, '°', 1), 'Искра не раньше, чем карта минус это число, пока внешний блок просит снизить момент. Какой это блок, не подтверждено. ' + KB),
 192: ('Резкое нажатие газа: позже искра', IGN, 0, 'vm', S(.75, '° позже', 1), 'На столько угол отступает в первый миг после нажатия, потом возвращается за десятую долю секунды. Защищает от звона. Стенд с мотором: +15° в таблице, угол упал ровно на 15° ниже.'),
 214: ('Холодный пуск: служебный выход, пауза', REST, 0, 'xdf', None, KB), 216: ('Холодный пуск: служебный выход, длительность', REST, 0, 'xdf', None, 'Одни нули = выключено, так в заводской прошивке. ' + KB),
 234: ('Клапан ХХ: открытие по внешнему запросу', IDLE, 0, 'xdf', None, 'Когда другой блок машины просит воздуха, это число заменяет работу регулятора. ' + KB),
 294: ('Клапан ХХ при пуске: добавка при слабом аккумуляторе', IDLE, 0, 'xdf', S(100/256, '%', 0), 'Одни нули = выключено, так в заводской прошивке. ' + KB),
 4: ('Момент впрыска: при пуске', FUEL, 0, 'vm', None, PHASE),
 8: ('Момент впрыска: частичный газ, VANOS выключен', FUEL, 0, 'vm', None, PHASE), 10: ('Момент впрыска: частичный газ, VANOS включён', FUEL, 0, 'vm', None, PHASE),
 12: ('Момент впрыска: полный газ, VANOS выключен', FUEL, 0, 'vm', None, PHASE), 14: ('Момент впрыска: полный газ, VANOS включён', FUEL, 0, 'vm', None, PHASE),
 16: ('Момент впрыска: поправка от температуры мотора', FUEL, 0, 'vm', None, '128 = без поправки. ' + PHASE),
 24: ('VANOS: включить с нагрузки', VAN, 1, 'sister', base[8]['scale'], 'Нагрузка, выше которой VANOS включается. Меньше число = включится раньше. Последняя точка с большим числом выключает VANOS на высоких оборотах.'),
 26: ('VANOS: выключить ниже нагрузки', VAN, 1, 'sister', base[8]['scale'], 'Держите ниже порога включения, иначе VANOS будет щёлкать туда-сюда.'),
 28: ('VANOS: добавка к порогу нагрузки от температуры', VAN, 0, 'xdf', base[8]['scale'], 'Прибавляется к обоим порогам нагрузки. Большое число на холодном моторе не даёт VANOS включиться. ' + KX),
 30: ('VANOS: держать, пока дроссель открыт меньше', VAN, 0, 'vm', S(100/255, '%', 0), 'Включённый VANOS остаётся, пока нагрузка выше порога выключения и дроссель открыт меньше этого числа. Прочитано в коде.'), 32: ('VANOS: включать, только если дроссель открыт меньше', VAN, 0, 'vm', S(100/255, '%', 0), 'Нужны оба условия: нагрузка выше порога включения и дроссель меньше этого числа. На стенде с нулями в таблице VANOS не включился.'),
 34: ('VANOS: сколько ждать после переключения', VAN, 0, 'xdf', None, 'Датчика положения нет: столько ЭБУ считает, что вал ещё поворачивается, и работает по картам выключенного VANOS. ' + KX),
 102: ('Топливо при ограничении скорости', FUEL, 0, 'xdf', MUL, 'Множитель топлива, пока работает ограничитель скорости. ' + KX),
 114: ('Резкое нажатие газа: добавка по оборотам и нагрузке', 'Разгон', 0, 'vm', None, 'Добавка от скорости открытия дросселя, до прихода воздуха. На стенде вдвое большие числа дали на 5% больше топлива через полсекунды после нажатия.'),
 172: ('Детонация на полном газу: с какого отскока угла добавлять топливо', KNOCK, 0, 'xdf', None, 'Сравнивается с суммой отскока угла всех шести цилиндров. ' + KX),
 226: ('Клапан ХХ: общий множитель от температуры', IDLE, 0, 'vm', MUL, '128 = без изменений. На виртуальном ЭБУ добавка 20% открыла клапан почти на столько же.'),
 254: ('Детонация: когда начинать слушать', KNOCK, 0, 'xdf', None, 'Начало окна после верхней мёртвой точки. ' + KX),
 258: ('Детонация: скачок нагрузки, после которого угол убирается заранее', KNOCK, 0, 'xdf', base[8]['scale'], KX),
 260: ('Детонация: сколько слушать', KNOCK, 0, 'xdf', None, 'Длина окна. ' + KX),
 262: ('Детонация: с какой нагрузки работает контроль', KNOCK, 0, 'xdf', base[8]['scale'], '255 = выключен. ' + KX),
 264: ('Детонация: через сколько вспышек возвращать угол', KNOCK, 0, 'xdf', None, 'Больше число = возвращает медленнее. ' + KX),
 266: ('Детонация: наибольший отскок угла', KNOCK, 0, 'xdf', S(.75, '°', 1), KX),
 268: ('Детонация: на сколько убирать угол за раз', KNOCK, 0, 'xdf', S(.75, '°', 1), KX),
 270: ('Детонация: наибольшее усиление, при котором датчик считается исправным', KNOCK, 0, 'xdf', None, KX),
 **{276 + 2*i: (f'Детонация: порог, цилиндр {c}', KNOCK, 0, 'xdf', None, 'Меньше число = чувствительнее. Цилиндр определён по таблице в коде. ' + KX) for i, c in enumerate((5, 3, 6, 2, 4, 1))},
 288: ('Детонация: порог, не используется 1', KNOCK, 0, 'xdf', None, 'Лишняя таблица: цилиндров шесть. ' + KX), 290: ('Детонация: порог, не используется 2', KNOCK, 0, 'xdf', None, 'Лишняя таблица: цилиндров шесть. ' + KX),
 296: ('Угол зажигания на ХХ: запасной', IGN, 0, 'xdf', DEG60, 'По оборотам, вместо обычного угла холостого хода. ' + BLIP),
 298: ('Топливо на ХХ: запасное', FUEL, 0, 'xdf', MUL, 'По оборотам, вместо обычной таблицы холостого хода. ' + BLIP),
}
PAIR = {94: (26, 0), 96: (26, 1), 98: (27, 0), 100: (27, 1), 154: (57, 0), 156: (57, 1), 168: (58, 0), 170: (58, 1)}
DR = {54: ', набор 1', 56: ', набор 2', 58: ', набор 1', 60: ', набор 2', 70: ', механика или P/N', 72: ', АКПП в D', 144: ', механика или P/N', 146: ', АКПП в D',
      150: ', механика или P/N', 152: ', АКПП в D', 206: ', набор 1', 208: ', набор 2', 44: ', вариант 1', 46: ', вариант 2', 48: ', вариант 3'}
T413 = {6: 1, 18: 2, 20: 3, 22: 4, 36: 7, 38: 8, 40: 9, 42: 10, 44: 11, 46: 11, 48: 11, 50: 13, 52: 14, 54: 15, 56: 15, 58: 17, 60: 17, 62: 16, 64: 18, 68: 6, 70: 19, 72: 19, 74: 20, 76: 21, 78: 22, 84: 23, 92: 25,
        104: 28, 106: 29, 108: 30, 110: 31, 112: 33, 116: 35, 118: 36, 120: 37, 122: 38, 124: 39, 126: 40, 128: 41, 132: 42, 134: 44, 136: 45, 138: 46, 140: 47, 142: 48, 144: 49, 146: 49, 148: 50,
        150: 55, 152: 55, 158: 53, 160: 51, 162: 52, 164: 54, 166: 5, 174: 59, 176: 60, 178: 61, 180: 62, 186: 93, 188: 94, 194: 70, 196: 71, 198: 68, 200: 69, 202: 72, 204: 73, 206: 74, 208: 74, 210: 75, 212: 76,
        218: 77, 220: 78, 222: 79, 224: 80, 228: 81, 230: 82, 232: 83, 236: 84, 238: 85, 240: 86, 242: 87, 244: 88, 246: 89, 248: 90, 250: 91, 252: 92, 292: 99}
T404 = {8: 1, 12: 2, 14: 3, 16: 4, 18: 7, 20: 8, 22: 9, 24: 10, 26: 11, 28: 11, 30: 11, 32: 13, 36: 14, 38: 15, 40: 17, 42: 19, 44: 22, 50: 23, 58: 25, 60: 26, 62: 27, 68: 28, 70: 29, 72: 30, 74: 31, 76: 33, 80: 35, 82: 36, 84: 37,
        86: 38, 90: 40, 92: 41, 94: 42, 96: 43, 98: 44, 100: 45, 102: 46, 104: 47, 106: 48, 108: 49, 110: 49, 112: 55, 116: 57, 118: 51, 120: 52, 122: 54, 124: 5, 126: 58, 128: 59, 130: 60, 134: 61, 136: 62, 138: 93, 140: 94,
        146: 70, 148: 71, 150: 68, 152: 72, 154: 73, 156: 74, 158: 75, 160: 76, 162: 77, 164: 78, 166: 79, 168: 80, 174: 81, 176: 82, 182: 83, 192: 91, 252: 99, 88: 39, 114: 50, 180: 84, 184: 87, 186: 88, 188: 89, 194: 92}
OWN404 = {
 190: ('Обороты ХХ: сразу после пуска', IDLE, 1, 'code', RPM10, 'Цель, пока работает режим пуска. Потом обороты плавно опускаются к обычным.'),
 170: ('Клапан ХХ: третья таблица открытия', IDLE, 0, 'sister', base[79]['scale'], 'В описании для этого блока название стоит под вопросом.'),
 218: ('Детонация: с какой нагрузки слушать датчики', KNOCK, 0, 'sister', base[8]['scale'], ''), 222: ('Детонация: наибольшая задержка угла', KNOCK, 0, 'sister', None, ''),
 34: ('Топливо: общая поправка от температуры', FUEL, 0, 'vm', MUL, '128 = без изменений. На виртуальном ЭБУ добавка 20% увеличила впрыск на 20% во всех режимах.'),
}
# Tables of the V8 found by comparing the code around each look-up with the 413 (44 to 53 of 56 neighbouring bytes are equal); the last two by the cell and the place, 22 and 32 of 56.
V8 = {78: 114, 46: 80, 48: 82, 52: 86, 54: 88, 56: 90, 142: 190, 144: 192, 178: 234, 254: 294, 256: 296, 258: 298}
for a, b_ in V8.items(): OWN404[a] = (*OWN[b_][:3], 'xdf', OWN[b_][4], OWN[b_][5].split(' На стенде')[0] if a != 144 else 'На столько угол отступает в первый миг после нажатия. Защищает от звона. Найдена по совпадению кода с 413.')
# Tables whose name follows from the code around the look-up, the same place in the 413 or, for the gearbox and the speed limiter, the code itself.
for a, b_ in {2: 2, 4: 4, 64: 102, 196: 214, 198: 216, 212: 258, 214: 254, 216: 260, 220: 264, 224: 268, 226: 270}.items(): OWN404[a] = (OWN[b_][0], OWN[b_][1], 0, 'code', *OWN[b_][4:])
_pump = lambda b_, t: (t + ', пока работает служебный выход', base[b_]['group'], 0, 'code', base[b_]['scale'], 'Вместо обычной таблицы, пока включён «Холодный пуск: служебный выход». ' + N33.PUMP)
OWN404 |= {
 6: ('Момент впрыска: обычная езда', FUEL, 0, 'code', None, PHASE), 10: ('Момент впрыска: полный газ', FUEL, 0, 'code', None, PHASE),
 66: (OWN[102][0] + N33.TWO, FUEL, 0, 'code', MUL, N33.TWO_),
 132: (N33.EGS + ': угол для полного запроса', GEAR, 0, 'code', S(.75, '° позже', 1), 'Автоматическая коробка перед переключением просит мотор ослабить тягу. ЭБУ умножает это число на долю запроса и настолько делает искру позже.'),
 172: ('Клапан ХХ: убавка на ходу, АКПП в D', IDLE, 0, 'code', S(100/256, '%', 1), 'Ось: скорость машины. Вычитается из открытия клапана.'),
 200: _pump(52, 'Прогрев катализатора: насколько позже искра'), 206: _pump(54, 'Прогрев катализатора: доля по оборотам и нагрузке'),
 202: _pump(19, 'Прогрев: добавка топлива на холостом ходу'), 204: _pump(15, 'Прогрев: добавка топлива'), 208: _pump(17, 'Прогрев: доля по оборотам и нагрузке'),
 **{230 + 2*i: (f'Детонация: граница шума {i+1}', KNOCK, 0, 'code', None, 'По среднему шуму ЭБУ выбирает одну из четырёх зон, у каждой свой множитель порога.') for i in range(3)},
 **{236 + 2*i: (f'Детонация: порог, цилиндр {c}', KNOCK, 0, 'code', None, 'Меньше число = чувствительнее. ' + N33.CEN) for i, c in enumerate((5, 4, 8, 6, 3, 7, 2, 1))},
}
DR404 = {26: DR[44], 28: DR[46], 30: DR[48], 108: ', набор 1', 110: ', набор 2'}
MATCH = {FUEL: 'впрыск', 'Пуск и прогрев': 'впрыск', 'Разгон': 'впрыск', IGN: ('угол', 'искра'), IDLE: 'клапан ХХ'}
ORDER = [92, 98, 100, 94, 96, 150, 152, 168, 170, 154, 156, 24, 26, 242, 250, 244]
ORDER404 = [58, 62, 60, 112, 126, 116, 192, 190]

NOTE33 = {328: '', 361: 'Работает с таблицей «Клапан ХХ: придержать при отпускании педали».', 404: 'Холоднее действует таблица «Момент впрыска: поправка от температуры мотора».', 452: '', 254: ''}
FIRST = {} # the entries of program 413: the sister programs take the words of their single numbers from there
def rest33(name, dirat, end):
    """Everything else in the calibration: single numbers, tables without an axis, service words (names33.py). Together with the entries above every byte has a name; block() checks it."""
    J, out, line = R33[name], [], lambda t, n, k=1, b=0: [dict(var='N', t=t, k=k, b=b, raw=list(range(n)))]
    def put(i, at, bits, n, x, ax=None):
        if isinstance(x[0], int): b = base[x[0]]; title, group, scale, note = b['title'], b['group'], b['scale'], NOTE33.get(x[0], b['note']); axes = b['axes']
        else: title, group, scale, note = x[:4]; axes = None
        if x[0] in (252, 253) and J['V']: scale = S(-.75, '°', 1, 54) # the V8 counts the spark from another mark, see 0xC058
        rows, cols = (n//2, 2) if x[0] == 304 else (6, 6) if x[0] == 494 else (n, 1)
        if n == 1: axes = ONE()
        elif x[0] == 304: axes = line('Режим угла', rows, 1, 1) + [b['axes'][1]]; note += ' 7: запрос АКПП.' if rows == 9 else ''
        elif ax: axes = line(ax[0], n, ax[1], ax[2]); axes[0].update(dec=1) if ax[1] % 1 else 0
        elif axes is None or len(axes[0]['raw']) != rows: axes = line('Строка списка', n, 1, 1)
        out.append(entry(i, at, rows, cols, bits, axes, title, group, 0, 'code', scale, note, no='', **(dict(const=True) if n == 1 else {})))
    for i, at, n in J['R']: r = N33.R[i]; put(1300 + i, at, r[1], n, r[3:], r[7] if len(r) > 7 else None)
    for m in out:
        t = N33.PROVED.get(N33.R[m['id']-1300][0])
        if t: m['note'] = (m['note'] + ' ' + t).strip(); m['proof'] = 'vm' if name in ('413', '404') else 'code'; m['note'] += '' if name in ('413', '404') else ' Проверено на блоке 413, код здесь такой же.'
    for i, at in J['A']: a = N33.A[i]; put(1600 + i, at, a[2], a[3], a[4:], a[8] if len(a) > 8 else None)
    for i, at in J['V']: r = N33.V8[i]; put(1650 + i, at, r[1], r[2], r[3:], r[7] if len(r) > 7 else None)
    if J['V']: a = N33.VA[0]; put(1649, J['A'][0][1] - 0x202 + a[0], a[1], a[2], a[3:], a[7])
    for k, (a, at) in enumerate(J['O']):
        b = FIRST[a]; t = 'Детонация: добавка топлива' if a == 0xD00A else b['title']
        out.append(entry(1720 + k, at, 1, 1, b['bits'], ONE(), t, b['group'], 0, 'code', b['scale'], b['note'].split(' Стенд')[0] if 'тенд' not in b['note'][:6] else '', no='', const=True))
    for k, at in enumerate(J['X']): put(1740 + k, at, 8 if k == 0 else 16, 1, N33.EWS[k])
    for k, (at, n) in enumerate(J['pad']): put(1800 + k, at, 8, n, ('Пустой байт' if n == 1 else 'Пустые байты', N33.SRV, N33.N, 'Код его не читает.' if n == 1 else 'Код их не читает.'))
    mark = end - 6 if I[name][end-6] == 15 else end
    put(1900, dirat, 16, (mark - dirat)//2, ('Оглавление: адреса таблиц', N33.SRV, N33.N, N33.NO))
    if mark < end: put(1901, mark, 16, 3, ('Метка калибровки', N33.SRV, N33.N, N33.NO))
    return out

def m33(name, dirat, curves, own, twin, extra, order, consts, shift=lambda i: i, like=None, real=lambda i: i):
    """like: the list was made for a sister program with the same table numbers; only its shapes are used, not its measured effects.
    real: the number of the same table in this program, None when it has no such table; then the numbers of the list stay as the names of the tables."""
    d, X, out, byidx = img(name), lst(like or name), [], {}
    m3 = shift(300) != 300
    back = {}
    for x in X:
        k = shift(x['idx']); back[k] = x['idx']
        if real(x['idx']) is None: continue
        at = w(d, dirat + real(x['idx'])); assert like or at == x['addr'], x['idx']; move = at - x['addr']
        if x['type'] == '?' and d[at:at+2] == b'\x1c\x08': # the last table of the list: an axis of speed / 10 (188B, 66DC) and eight cells, taken for a bare row by the list
            a, at = steps(d, at); out.append((k, x, at, [a])); continue
        shared = x['type'] in ('row', '?') or str(x['type']).startswith('1D, ось')
        if x['type'] in ('axis', 'общая ось'): byidx[k] = steps(d, at)[0]; continue
        if shared: axes = None
        else:
            two, axes = x['type'] == '2D', []
            for _ in range(1 + two): a, at = steps(d, at); axes.append(a)
            # the list was made from another calibration of the same program: breakpoints may differ, cells and counts may not
            assert at == x['data'] + move and [(int(a['var'], 16), len(a['raw'])) for a in axes] == [(q['cell'], len(q['bp'])) for q in (x['x'], x['y']) if isinstance(q, dict)] or (real(200) != 200 and x['idx'] == 132 and axes[0]['var'] == 'D7' and len(axes[0]['raw']) == 4), x['idx'] # 609 and 177 take this one by coolant
        out.append((k, x, at, axes))
    res = []
    for k, x, at, axes in out:
        if axes is None: # knock tables share one axis stored as a table of its own
            r10, r16, r2 = (byidx.get(i) for i in ((210, 228, None) if 210 in byidx else (256, 272, 274)))
            axes = {10: [r10], 16: [r16], 32: [r16, r2]}.get(x['size'])
            if not axes: continue
        cells = [a['var'] for a in axes]
        axes = [dict(a, var=CELL.get(a['var'], '?' + a['var'])) for a in axes]
        for a in axes: # 1C is a scratch cell: the instruction before the look-up fills it with engine speed / 10 or, for the limit of the M3 programs, with road speed (187B)
            if a['var'] == '?1C': a['var'] = 'KMH' if k == 1134 else 'R10'
            if a['var'] == '?1D' and twin is T404: a['var'] = 'KMH' # the road speed, copied there just before
        n, m = len(axes[0]['raw']), len(axes[1]['raw']) if len(axes) > 1 else 1
        eff = '' if like else x.get('effect') or ''; eff = '' if eff.startswith(('не ', 'нет')) else eff
        note = ''
        if k in own: title, group, main, proof, scale, note = own[k]
        elif k in PAIR and twin is T413:
            b = base[PAIR[k][0]]; v = PAIR[k][1]
            title, group, main, proof, scale = f"{b['title']}, {P[v]}", b['group'], 1, 'sister', b['scale']
            note = f"Работает, когда {P[v]}." + (' 1,00 = расчётная подача.' if b['group'] == FUEL else ' Больше число = искра раньше.')
        elif k in twin:
            b = base[twin[k]]; title, group, main, proof, scale, note = b['title'] + extra.get(k, ''), b['group'], b['main'], 'twin', b['scale'], b['note']
            if k in (44, 46, 48) and twin is T413 or k in (26, 28, 30) and twin is T404: title, note = 'Сглаживание нагрузки: без педали' + extra[k], 'Какая из трёх таблиц для какого случая, не подтверждено.'
            if [a['var'] for a in axes] != [a['var'] for a in b['axes']]: note = ''
            note = re.sub(r'[^.]*(?:[Нн]а стенде|7951|M52B28)[^.]*\.', '', note).strip()
        else:
            cyl = twin is T413 and 276 <= k <= 290 or twin is T404 and 230 <= k <= 250
            title = (f"Детонация: пороги датчиков, таблица {k:04X}" if cyl else f"Таблица {real(x['idx']):04X}: " + ' и '.join(WHAT.get(a['var'], 'ячейка ' + a['var'][1:]) for a in axes))
            group, main, proof, scale = KNOCK if cyl or twin is T413 and 256 < k < 292 or twin is T404 and 210 < k < 252 else REST, 0, 'none', None
        if scale and scale['unit'] == '°' and scale['b'] == -22.5: scale = DEG60
        if eff:
            hit = MATCH.get(group)
            if proof in ('twin', 'sister') and hit and any(h in eff for h in ((hit,) if isinstance(hit, str) else hit)): proof = 'vm'
            note = (note + ' ' if note else '') + 'Виртуальный ЭБУ, добавка 20% к таблице: ' + eff + '.'
        res.append(entry(k if not m3 else x['idx'], at, n, m, 8, axes, title, group, main, proof, scale, note, no='%04X' % real(x['idx'])))
    res.append(entry(1000, curves, 32, 8, 16, [dict(var='MAF5', raw=[i*8 for i in range(32)]), dict(var='+5', raw=list(range(8)))], 'Характеристика ДМРВ', SENS, 1, 'sister',
        base[100]['scale'], 'Сколько кг воздуха в час соответствует сигналу датчика: число в файле / 4. Меняют целиком при установке другого ДМРВ. Напряжение на оси примерное: 5 В делятся на 256 точек.', no=''))
    for n, (addr, bits, title, group, main, scale, note) in enumerate(consts):
        res.append(entry(1001 + n, addr, 1, 1, bits, ONE(), title, group, main, 'sister', scale, note, no='', **({} if main else dict(const=True))))
    for i, addr, title, group, bits, proof, scale, note in numbers(name): res.append(entry(i, addr, 1, 1, bits, ONE(), title, group, 0, *(('xdf', scale, note + ' Проверено на блоке 413, код здесь такой же.') if proof == 'vm' and twin is T404 else (proof, scale, note)), no='', const=True))
    if name == '413': FIRST.update({m['addr']: m for m in res if m['id'] > 1000 and m['id'] < 1300})
    res += rest33(name, dirat, END33[name])
    if twin is T413:
        # Changed one at a time on the running engine of the bench (tools/worker12/frame196.inc), on all three programs: exactly this moved, and by as much.
        for m in res:
            if m['title'] in SEEN and not (real(200) != 200 and m['title'].startswith('Вентиляция бака')): m['proof'] = 'vm'; m['note'] = (m['note'].replace('единицы не подтверждены', 'единицы оси не подтверждены') + ' ' + SEEN[m['title']]).strip()
    elif twin is T404:
        for m in res:
            if m['title'] == 'Отсечка по оборотам': m['proof'] = 'vm'; m['note'] += ' Стенд с мотором: V8 упирается в это число.'
    rank = {1000: 99, 1001: 50, 1002: 51, **{(i if not m3 else back[i]): j for j, i in enumerate(order)}}
    return sorted(res, key=lambda m: (rank.get(m['id'], 999), m['id']))

SEEN = {
    'Топливо: холостой ход': 'Стенд с мотором: +20% к таблице, топлива на 20% больше на холостом ходу.',
    'Топливо: полный газ, VANOS включён': 'Стенд с мотором: +10% к таблице, смесь примерно с 13,8 стала 12,5.',
    'Угол зажигания: полный газ, VANOS включён': 'Стенд с мотором: +6° в таблице, угол вырос на 6°.',
    'Угол зажигания: холостой ход, механика или P/N': 'Стенд с мотором: угол на холостом ходу меняется вместе с таблицей.',
    'Время накопления катушек': 'Стенд с мотором: заряд катушек меняется вместе с таблицей.',
    'Вентиляция бака: открытие клапана': 'Стенд с мотором: команда клапану меняется на столько же.',
    'Обороты ХХ': 'Стенд с мотором: +200 об/мин в таблице, мотор держит на 190 больше.',
    'VANOS: включить с нагрузки': 'Стенд с мотором: пока порог выше нагрузки, VANOS не включается.',
    'Характеристика ДМРВ': 'Стенд с мотором: +10% к кривой, смесь богаче на 9–10%.',
    'Константа форсунок': 'Стенд с мотором: +10%, топлива и нагрузки больше.',
    'Отсечка по оборотам': 'Стенд с мотором: на 1000 об/мин ниже, и мотор упирается на 1000 ниже.',
    'Отсечка: обороты в зависимости от скорости': 'Стенд с мотором: на 1000 об/мин ниже, и мотор упирается на 1000 ниже.',
    'Полный газ: через сколько секунд после включения зажигания': '',
    'Полный газ: с какой температуры мотора': '', 'Топливо: общий множитель': '',
    'Время открытия форсунок': 'ЭБУ передаёт её той же микросхеме форсунок, что и момент впрыска.'}
def consts(inj, rev, least, mult, more=()):
    c = [(inj, 16, 'Константа форсунок', FUEL, 1, S(1/43478, '×', 3), '1,000 = форсунки 17,16 lb/h. Вместе с ней меняется нагрузка, и угол зажигания уходит: оси нагрузки нужно пересчитать на то же число.')]
    if rev: c.append((rev, 16, 'Отсечка по оборотам', FUEL, 1, S(.25, 'об/мин'), 'Максимальные обороты: выше ЭБУ отключает топливо.'))
    c += [(mult, 16, 'Лямбда: точка отсчёта поправки', LAM, 0, S(1/32768, '×', 3), 'От этого числа ЭБУ отсчитывает поправку по зонду. Топливо им не изменить: в 7951 на этом месте общий множитель, а здесь на стенде 413 поправка на 10% ничего не дала. Лучше не трогать.'),
          (least, 16, 'Самый короткий впрыск', FUEL, 0, S(.002, 'мс', 2), 'Короче ЭБУ не впрыскивает. Найден по месту в списке констант 7951.')]
    return c + list(more)

# ---------------------------------------------------------------- Siemens MS40: axes are separate lists, almost no names
# The conditions of the full-load maps, read in the program (CMP 0,[127C]; CMPB coolant) and seen on the bench: the maps really stay unused until both are met.
def LATE(timer, coolant): return [
    (timer, 16, 'Полный газ: через сколько секунд после включения зажигания', FUEL, 0, S(.01, 'с', 0), 'Пока это время не прошло, карты полного газа не работают вообще: ЭБУ берёт обычные. 0 = работают сразу.'),
    (coolant, 8, 'Полный газ: с какой температуры мотора', FUEL, 0, S(.75, '°C', 0, -48), 'На более холодном моторе карты полного газа не работают.')]
# Which cell of the ECU feeds an axis was read in the program (docs/blocks/axes_ms40.json): the byte loaded just before the search along that axis.
# Units: load 1/256 word = 5.4257 mg of air a stroke on MS40.0 and half of it on MS40.1 (the program divides the flow, 0.25 kg/h, by the speed);
# injection 4 us (every cell of the start tables is then a whole half millisecond); spark 0.375 degrees from -23.6 and the flow 0.25 kg/h (cell 0296) are the figures of
# BMW's own diagnostic description of MS40.1 (EDIABAS, 1996); it also ties the knock averages 0276.. to cylinders 1, 5, 3, 6, 2, 4.
def names40(v):
    late = v == '1'; L = S(2.71285 if late else 5.4257, 'мг', 0); T = lambda q: S(.004, 'мс', q); A = S(.375, '°', 1, -23.625); D = S(.375, '°', 1, -48)
    FU = 'Без задержки форсунки. Одна единица ЭБУ = 4 мкс: вывод из круглых чисел пусковых таблиц.'
    AN = ' Градусы по шкале диагностики BMW для MS40.1.'
    t = {} # address: title, group, main, proof, scale, note
    def put(a1, a0, *x):
        a = a1 if late else a0
        if a: t[a] = x
    put(0xD196, 0xE220, 'Топливо: время впрыска', FUEL, 1, 'vm', T(2), FU)
    put(0xD32C, 0, 'Угол зажигания, VANOS включён', IGN, 1, 'vm', A, 'Работает, когда распредвал повернулся.' + AN)
    put(0xD3F0, 0, 'Угол зажигания, VANOS выключен', IGN, 1, 'vm', A, 'Работает, пока распредвал в исходном положении.' + AN)
    put(0, 0xE3B6, 'Угол зажигания', IGN, 1, 'vm', A, AN.strip())
    put(0xD318, 0xE3A2, 'Обогащение на полном газу', FUEL, 1, 'vm', S(100/256, '%', 1), 'Добавка к карте топлива, когда дроссель открыт полностью.')
    put(0xD4EA, 0xE4B0, 'Полный газ: с какого открытия дросселя', FUEL, 1, 'vm', S(.47, '%', 0), 'Выше ЭБУ сразу добавляет топливо и перестаёт слушать лямбда-зонд. Наибольшее число = никогда. Шкала из описания MS41.')
    put(0xD0B8, 0xE112, 'Задержка форсунки от напряжения', FUEL, 0, 'vm', S(.032, 'мс', 2), 'Прибавляется к каждому впрыску. Меняйте под другие форсунки.')
    put(0xDA0E, 0xE970, 'Пуск: время впрыска', 'Пуск и прогрев', 1, 'vm', T(1), FU)
    put(0xDA3C, 0xE99E, 'Пуск: самый первый впрыск', 'Пуск и прогрев', 0, 'vm', T(1), 'Одна порция до первой вспышки.')
    put(0xD9EA, 0xE938, 'Пуск: как убывает впрыск', 'Пуск и прогрев', 0, 'vm', S(1/256, '×', 2), 'Множитель к времени впрыска при пуске.')
    put(0xDAFA, 0xEA44, 'Обороты холостого хода', IDLE, 1, 'vm', S(8, 'об/мин'), 'Механическая коробка или P и N, кондиционер выключен.')
    put(0xD090, 0xE0EE, 'Клапан холостого хода: открытие по нужному воздуху', IDLE, 0, 'vm', S(100/65536, '%', 1), '')
    put(0xD0AA, 0xE100, 'Клапан холостого хода: поправка на напряжение', IDLE, 0, 'vm', MUL, '')
    put(0xCFB2, 0xDFDA, 'Если отказал ДМРВ: нагрузка по дросселю и оборотам', SENS, 0, 'vm', L, 'Запасная нагрузка вместо расходомера, мг воздуха на ход.')
    put(0xCFE4, 0xE00C, 'Если отказали ДМРВ и датчик дросселя: нагрузка по оборотам', SENS, 0, 'vm', L, '')
    put(0xCF7E, 0xDFA6, 'Если отказал датчик дросселя: его сигнал по расходу воздуха', SENS, 0, 'vm', S(5/256, 'В', 2), '')
    put(0xD078, 0xE0DA, 'Плотность воздуха по температуре', SENS, 0, 'code', S(1/128, '×', 3), 'Для запасной нагрузки и расчёта холостого хода. На топливо при исправном ДМРВ не влияет.')
    put(0xD568, 0xE4CA, 'Угол: поправка на температуру воздуха', IGN, 0, 'vm', D, '')
    put(0xD504, 0, 'Угол: поправка по нагрузке и оборотам', IGN, 0, 'vm', D, '')
    put(0xD086, 0xE0E4, 'Число по напряжению для процессора зажигания', IGN, 0, 'code', None, 'Зависит только от напряжения сети и уходит в процессор зажигания. Похоже на время накопления катушек.')
    put(0xD704, 0, 'VANOS: включать выше этой нагрузки, холодный мотор', VAN, 0, 'code', L, 'Наибольшее число = никогда. На полном газу вместо неё границы по оборотам.')
    put(0xD70E, 0, 'VANOS: включать выше этой нагрузки, прогретый мотор', VAN, 1, 'vm', L, 'Наибольшее число = никогда. На полном газу вместо неё границы по оборотам.')
    put(0xCFF4, 0xE01E, 'Контроль искры: наименьшая длительность горения', IGN, 0, 'code', None, 'Искра короче этого числа считается ошибкой зажигания. При такой ошибке ЭБУ перестаёт слушать лямбда-зонд.')
    KN = 'Порог = средний шум этого цилиндра × число. Выше порога ЭБУ убирает угол у этого цилиндра. Меньше число = чувствительнее.'
    WI = 'Название из описания для TunerPro, на стенде не проверено. К какому цилиндру относится, неизвестно.'
    for k, cyl in enumerate((1, 5, 3, 6, 2, 4)): put(0xDDBC + 0x34*k, 0xED94 + 0x44*k, f'Детонация: порог, цилиндр {cyl}', KNOCK, 0, 'vm', S(1/32, '×', 2), KN)
    for k in range(6):
        put(0xDEF4 + 0x34*k, 0xEF3E + 0x44*k, f'Детонация: начало окна, {k+1} из 6', KNOCK, 0, 'xdf', None, WI)
        put(0xE02C + 0x34*k, 0xF0D6 + 0x44*k, f'Детонация: конец окна, {k+1} из 6', KNOCK, 0, 'xdf', None, WI)
    c = [(0xCE9D if late else 0xDEBA, 'Отсечка по оборотам', FUEL, 1, S(32, 'об/мин'), 'Выше ЭБУ отключает цилиндры по одному.'),
         (0xCEE1 if late else 0xDEF6, 'Константа форсунок', FUEL, 1, S(1/256, '×', 3, .5), 'Общий множитель впрыска. 1,000 = заводские форсунки, наибольшее 1,496. ЭБУ читает её при включении зажигания: на ходу не меняется.')]
    LB = 'Ниже этих оборотов ЭБУ не поправляет смесь по лямбда-зонду. '
    c += [(0xCE80 if late else 0xDEA1, 'Лямбда-регулирование: с каких оборотов', FUEL, 0, S(32, 'об/мин'), LB + ('8000 = никогда, так стоит в этом файле. Чтобы зонд заработал, поставьте 416, как в MS40.0, и смените вариант зонда на 3.' if late else ''))]
    if late: c += [(0xCDA6, 'Вариант зонда: 7 = без зонда, 3 = с зондом', FUEL, 0, None, 'Со значением 7 ЭБУ зонд не опрашивает. Кроме этого байта нужен порог оборотов лямбда-регулирования. Проверено на стенде: с обеими правками смесь держится у 14,7.')]
    if late: c += [(0xCEAA, 'VANOS на полном газу: включать с оборотов', VAN, 0, S(32, 'об/мин'), ''), (0xCEA4, 'VANOS на полном газу: выключать с оборотов', VAN, 0, S(32, 'об/мин'), '')]
    return t, c
R40 = json.load(open(here/'rest40.json')) # MS40.1 -> MS40.0
def ms40(name, rpm):
    d, out = img(name), []; J = lst(name)['tables']; v = name[-1]; named, const = names40(v); L = S(2.71285 if v == '1' else 5.4257, 'мг', 0)
    var = lst40[name] | N40.axes(v, L); wide40 = {int(x, 16) for x in N40.WIDE[v].split()}; T1, T0 = N40.tables(L), N40.tables0(L)
    assert set(named) <= {t['rom'] for t in J}, [hex(a) for a in set(named) - {t['rom'] for t in J}]
    def ax(a):
        n = d[a]; wide = a in wide40; k = 'M32' if a == rpm else var['%04X' % a]
        raw = [w(d, a+2+2*i) for i in range(n)] if wide else list(d[a+1:a+1+n])
        return dict(var=k) | (dict(k) if isinstance(k, dict) else {}) | dict(at=a + (2 if wide else 1), enc='word' if wide else 'byte', raw=raw, no='%04X' % a)
    for t in J:
        # the first axis runs fastest: the other order gives torn surfaces in 72 of 75 two-axis tables
        axes = [ax(t[k]) for k in ('axis2', 'axis1') if t[k]]
        n, m = t['cols'], t['rows'] if len(axes) > 1 else 1
        assert len(axes[0]['raw']) == n and (m == 1 or len(axes[1]['raw']) == m), t
        no = f"{t['group']}.{t['index']}"
        i = t['group']*100 + t['index']
        if t['rom'] in named: ti, g, main, proof, scale, note = named[t['rom']]
        else: ti, g, scale, note = T0.get(i) or T1[N40.T0[i]] if v == '0' else T1[i]; main, proof = int(ti.startswith('Угол зажигания: холостой')), 'vm' if ti in N40.PROVED[v] else 'code'
        out.append(entry(i, t['rom'], n, m, 8 if i in N40.NARROW[v] else 8*t['width'], axes, ti, g, main, proof, scale, note, no=no))
    for k, (a, ti, g, main, scale, note) in enumerate(const): out.append(entry(2001 + k, a, 1, 1, 8, ONE(), ti, g, main, 'vm', scale, note, no='', **({} if main else dict(const=True))))
    def put(i, a, bits, n, ti, g, scale, note): out.append(entry(i, a, n, 1, bits, ONE() if n == 1 else [dict(var='N', t='Строка списка', k=1, b=1, raw=list(range(n)))], ti, g, 0, 'vm' if ti in N40.PROVED[v] else 'code', scale, note, no='', **(dict(const=True) if n == 1 else {})))
    for k, (a, *x) in enumerate(N40.numbers(L)):
        if v == '1': put(2101 + k, a, *x)
        elif '%04X' % a in R40: put(2101 + k, int(R40['%04X' % a], 16), *x)
    if v == '0':
        for k, (a, *x) in enumerate(N40.numbers0(L)): put(2601 + k, a, *x)
    at = 0xFC90 if v == '1' else 0xFBE0; V = [w(d, at + 2*i) for i in range(16)]; lo, hi = V[0], V[14]
    for k, a in enumerate(V[4:14]): put(2801 + k, a, 16, 1 + w(d, a), f'Оглавление: таблицы группы {k}', N40.SRV, N40.N, N40.NO + 'Первое число: сколько таблиц, дальше их адреса.')
    sums = [r['at'] for r in ranges40(d, int(v)) if lo <= r['at'] < hi]
    for k, a in enumerate(sums): put(2821 + k, a, 16, 1, 'Контрольная сумма раздела', N40.SRV, S(1, 'число ЭБУ'), N40.NO + 'Программа пересчитывает её сама.')
    text = 0xCDAC if v == '1' else 0xDDDA; put(2851, text, 8, 6, 'Номер калибровки, буквами', N40.SRV, N40.N, N40.NO); put(2852, text + 6, 8, 12 if v == '0' else 12, 'Метка калибровки', N40.SRV, N40.N, N40.NO)
    first = []
    for m in sorted(out, key=lambda m: m['id']):
        if m['main'] and m['group'] not in first: first.append(m['group'])
    return sorted(out, key=lambda m: (not m['main'], first.index(m['group']) if m['main'] else 0, m['id']))

def signs(d, *at): return [dict(at=a, hex=d[a:a+n].hex()) for a, n in at]
def ranges40(d, v):
    if v == 0:
        r = []
        for q in (0xFC00, 0xFBE0): e = w(d, q+28) - 2; r.append((w(d, q), e))
    else: r = [(p - 2, w(d, p-2)) for p in (w(d, 0xFC90 + 2*i) for i in range(14))]
    r = sorted(set(r))
    if v: # the owner's MS40.0 file came with two wrong sums, build_ms40_fast.py corrects both
        for a, e in r: assert sum(d[a:e]) & 0xffff == w(d, e), hex(a)
    assert all(r[i][1] + 2 <= r[i+1][0] for i in range(len(r)-1)), [tuple(map(hex, x)) for x in r]
    return [dict(a=a, b=e, at=e, hi=False) for a, e in r]
def hisum(d, a, b): assert sum(d[a:b]) & 0xffff == d[b] << 8 | d[b+1], hex(b); return [dict(a=a, b=b, at=b, hi=True)]

def FACTOR(a, up): return [
    (a, 8, 'Топливо: общий множитель', FUEL, 0, MUL, 'Умножает весь впрыск во всех режимах, нагрузку и угол не трогает. 1,00 = без изменений. Стенд с мотором: 1,125 дало на 12% больше топлива.'),
    (up, 16, 'Лямбда: сколько ЭБУ может доучить в плюс', LAM, 0, S(100/32768, '%', 1), 'Предел выученной добавки топлива. ' + KX),
    (up + 2, 16, 'Лямбда: сколько ЭБУ может доучить в минус', LAM, 0, S(100/32768, '%', 1, -200), 'Предел выученного убавления топлива. ' + KX)]
T_, L_, R_, AIR_ = S(.75, '°C', 0, -48), base[8]['scale'], S(40, 'об/мин'), S(.25, 'кг/ч')
FAR = 'Меняйте при большом ДМРВ или наддуве. Проверено на стенде: за пределом ЭБУ ставит ошибку 41, бросает показания ДМРВ и считает воздух по дросселю.'
NUM = [ # single numbers: title, group, bits, proof, scale, note, address in 413, 413_609, 413_177, 413_0800, 413m3, 404, 404ews and 484. The addresses were found by the code around the instruction that reads them.
 ('ДМРВ: ошибка, если расход больше', SENS, 16, 'vm', AIR_, FAR, 'D23E E242 E242 D240 D23C C252 DE58'),
 ('ДМРВ: ошибка, если расход меньше', SENS, 16, 'vm', AIR_, '0 = не проверять. Стенд: ниже этого числа ЭБУ считает воздух по дросселю.', 'D240 E244 E244 D242 D23E C254 DE5A'),
 ('ДМРВ: предел расхода на оборот', SENS, 16, 'xdf', S(1000*4*.25/65536, 'кг/ч на 1000 об/мин', 0), 'Ошибка 41, если расход дольше 200 проверок подряд выше. При наддуве мешает раньше общего предела. ' + KB, 'D244 E248 E246 D246 D242 C256 DE5C'),
 ('Нагрузка в момент включения', 'Пуск и прогрев', 8, 'vm', L_, 'С этой нагрузкой ЭБУ считает впрыск, пока идёт пуск. Стенд: вдвое меньше, и топлива на пуске вдвое меньше, мотор не заводится.', 'D058 E05A E05A D056 D056 - -'),
 ('Пуск: горячий, если мотор теплее', 'Пуск и прогрев', 8, 'xdf', T_, KB, 'D05B E05D E05D D059 D059 C052 DC54'),
 ('Пуск: холодный, если мотор холоднее', 'Пуск и прогрев', 8, 'xdf', T_, KB, 'D05C E05E E05E D05A D05A C053 DC55'),
 ('Пуск: доля топлива при повторном холодном пуске', 'Пуск и прогрев', 8, 'xdf', S(100/256, '%', 0), KB, 'D06B E06D E06D D069 D069 C060 DC62'),
 ('Разгон: общая сила добавки', 'Разгон', 8, 'vm', MUL, 'Стенд: больше число, больше топлива на резком нажатии.', 'D087 E08B E08B D085 D085 C07A DC7C'),
 ('Разгон: с какого рывка педали', 'Разгон', 8, 'xdf', None, 'Меньше число = чувствительнее. ' + KB, 'D086 E08A E08A D084 D084 C079 DC7B'),
 ('Разгон: добавка только до оборотов', 'Разгон', 16, 'xdf', S(.25, 'об/мин'), KB, 'D034 E036 E036 D032 D032 C036 DC38'),
 ('Детонация: добавка топлива, полный газ', KNOCK, 8, 'xdf', None, KB, 'D01E E01E E01E D01E D01E - -'), ('Детонация: добавка топлива, обычная езда', KNOCK, 8, 'xdf', None, KB, 'D00A E00A E00A D00A D00A - -'),
 ('Детонация: слушать с оборотов', KNOCK, 8, 'xdf', R_, KB, 'D0D5 E0D9 E0D9 D0D3 D0D3 C0DE DCE0'), ('Детонация: слушать с температуры мотора', KNOCK, 8, 'xdf', T_, KB, 'D0D6 E0DA E0DA D0D4 D0D4 C0DF DCE1'),
 ('Холодный угол: нагрузка переключения таблиц', IGN, 8, 'xdf', L_, KB, 'D062 E064 E064 D060 D060 - -'), ('Холодный угол: обороты переключения таблиц', IGN, 8, 'xdf', R_, KB, 'D063 E065 E065 D061 D061 - -'),
 ('Горячий угол: действует с нагрузки', IGN, 8, 'xdf', L_, KB, 'D064 E066 E066 D062 D062 C059 DC5B'),
 ('Обороты ХХ: не ниже этого с кондиционером', IDLE, 8, 'xdf', RPM10, KB, 'D0A5 E0A9 E0A9 D0A3 D0A3 C0A1 DCA3'),
 ('Клапан ХХ: наибольшее открытие', IDLE, 8, 'vm', S(100/255, '%', 0), 'Стенд: при слишком малом числе мотор глохнет.', 'D0AF E0B3 E0B3 D0AD D0AD C0AB DCAD'),
 ('Клапан ХХ: обучение с температуры мотора', IDLE, 8, 'xdf', T_, KB, 'D0B1 E0B5 E0B5 D0AF D0AF C0AF DCB1'),
 ('Лямбда: включать с температуры, езда', LAM, 8, 'vm', T_, 'Стенд: пока мотор холоднее, поправка по зонду не включается.', 'D0BF E0C3 E0C3 D0BD D0BD C0C1 DCC3'),
 ('Лямбда: включать с температуры, ХХ', LAM, 8, 'vm', T_, 'Стенд: пока мотор холоднее, поправка по зонду не включается.', 'D0C0 E0C4 E0C4 D0BE D0BE C0C2 DCC4'),
 ('Лямбда: запас температуры при первом включении', LAM, 8, 'xdf', S(.75, '°C'), KB, 'D0C1 E0C5 E0C5 D0BF D0BF C0C3 DCC5'),
 ('Лямбда: включать с оборотов', LAM, 8, 'xdf', R_, KB, 'D0BD E0C1 E0C1 D0BB D0BB C0C0 DCC2'),
 ('Лямбда: скорость для отложенного включения', LAM, 8, 'xdf', KMH, KB, 'D0BC E0C0 E0C0 D0BA D0BA C0BF DCC1'),
 ('Лямбда: граница богато/бедно', LAM, 8, 'xdf', None, 'Число АЦП, перевод в вольты для этого блока не подтверждён. ' + KB, 'D0C2 E0C6 E0C6 D0C0 D0C0 C0C4 DCC6'),
 ('Лямбда: зонд молчит, верхняя граница', LAM, 8, 'xdf', None, KB, 'D0C3 E0C7 E0C7 D0C1 D0C1 C0C5 DCC7'), ('Лямбда: зонд молчит, нижняя граница', LAM, 8, 'xdf', None, KB, 'D0C4 E0C8 E0C8 D0C2 D0C2 C0C6 DCC8'),
 ('Лямбда: пауза после большой нагрузки', LAM, 16, 'xdf', S(.01, 'с', 2), KB, 'D03C E03E E03E D03A D03A C03E DC40'),
 ('Лямбда: обучение на ХХ, расход до', LAM, 16, 'xdf', AIR_, KB, 'D042 E044 E044 D040 D040 C044 DC46'), ('Лямбда: обучение на ходу, расход от', LAM, 16, 'xdf', AIR_, KB, 'D044 E046 E046 D042 D042 C046 DC48'),
 ('Лямбда: обучение на ходу, нагрузка от', LAM, 8, 'xdf', L_, KB, 'D0CB E0CF E0CF D0C9 D0C9 C0CD DCCF'), ('Лямбда: обучение на ХХ, обороты до', LAM, 8, 'xdf', R_, KB, 'D0CC E0D0 E0D0 D0CA D0CA C0CE DCD0'),
 ('Лямбда: обучение только с температуры двигателя', LAM, 8, 'xdf', T_, KB, 'D0CD E0D1 E0D1 D0CB D0CB C0CF DCD1'), ('Лямбда: обучение только при воздухе холоднее', LAM, 8, 'xdf', T_, KB, 'D0CE E0D2 E0D2 D0CC D0CC C0D0 DCD2'),
 ('Лямбда: наибольшее уменьшение топлива', LAM, 16, 'xdf', S(100/32768, '%', 1, -100), KB, 'D24E E252 E250 D250 D24C C260 DE66'), ('Лямбда: наибольшее добавление топлива', LAM, 16, 'xdf', S(100/32768, '%', 1, -100), KB, 'D250 E254 E252 D252 D24E C262 DE68'),
 ('VANOS: разрешить с температуры мотора', VAN, 8, 'vm', T_, 'Достаточно одного из двух: тёплый мотор или тёплый воздух. Проверено на стенде.', 'D0E8 E0EC E0EC D0E6 D0E6 - -'),
 ('VANOS: разрешить с температуры воздуха', VAN, 8, 'vm', T_, 'Достаточно одного из двух: тёплый мотор или тёплый воздух. Проверено на стенде.', 'D0E9 E0ED E0ED D0E7 D0E7 - -'),
 ('VANOS: включать без условий со скорости', VAN, 8, 'xdf', KMH, KB, 'D0E7 E0EB E0EB D0E5 D0E5 - -'),
 ('Вентиляция бака: с температуры мотора', GEAR, 8, 'xdf', T_, KB, 'D0D3 E0D7 E0D7 D0D1 D0D1 C0D6 DCD8'),
 ('Мягкое ограничение оборотов, если датчик скорости неисправен', FUEL, 8, 'xdf', R_, 'Выше ЭБУ убавляет угол и меняет смесь, топливо не отключает. ' + KB, 'D27E E283 E281 D280 D27C - -'),
]
def numbers(name):
    at = ('413', '413_609', '413_177', '413_0800', '413m3', '404', '404ews').index('404ews' if name == '484' else name)
    return [(1101 + i, int(a.split()[at], 16), *x) for i, (*x, a) in enumerate(NUM) if a.split()[at] != '-']
# The relatives of the 413: the same tables in the same order. 609 has no table 00C8, 177 also none of the two throttle limits of VANOS.
R609 = lambda i: None if i == 200 else i - 2 if i > 200 else i
R177 = lambda i: None if i in (30, 32, 200) else i - 6 if i > 200 else i - 4 if i > 32 else i
END33 = {'413': 0xE7B0, '413_609': 0xF7A6, '413_177': 0xF77C, '413_0800': 0xE7C2, '413m3': 0xE7BE, '404': 0xD148, '404ews': 0xED60, '484': 0xED60}
R33 = json.load(open(here/'rest33.json')) # where the same numbers stand in the sister programs
I = {'7951': (root/'firmware/7951/7951.bin').read_bytes()} | {n: img(n) for n in ('400', '403', '413', '413_609', '413_177', '413_0800', '413m3', '404', '404ews', '484', 'ms40_0', 'ms40_1')}
OWNM3 = {**OWN, 1134: ('Отсечка: обороты в зависимости от скорости', FUEL, 1, 'sister', S(40, 'об/мин'), 'Ось: скорость машины.')}
M3IDX = lambda i: i if i < 134 else 1134 if i == 134 else i - 2 # M3 has one table more
SPEED = lambda a, b: [(a, 8, 'Ограничитель скорости', FUEL, 0, KMH, 'Топливо отключается, когда скорость превысит это число плюс запас.'), (b, 8, 'Ограничитель скорости: запас', FUEL, 0, KMH, '')]
KNOCK_AT = {'413': (0x1875, 0x177A, 6), '413_0800': (0x1875, 0x177A, 6), '413m3': (0x1875, 0x177A, 6), '413_609': (0x1874, 0x177A, 6), '413_177': (0x1874, 0x177A, 6), '404': (0x1888, 0x178E, 8), '404ews': (0x18CD, 0x17D4, 8), '484': (0x18CD, 0x17D4, 8), 'ms40_0': (0x2FB, 0, 6), 'ms40_1': (0x301, 0, 6)}
def proto(id):
    """knock: where the program keeps the retard of each cylinder: the zone (with the common retard three bytes on), the quick part, cylinders. MS40: the retards themselves."""
    p = link(id)
    if id in KNOCK_AT: p['knock'] = list(KNOCK_AT[id])
    return p
def link(id): # 413_609, 413_177: no Full Online exists, only the bench
    """How Full Online of this program talks and where its RAM copy of the maps is (owner's protocol files)."""
    c3 = lambda ptr, last, win, tele, mode, consts: dict(kind='frame', ptr=ptr, last=last, start=win, end=0x1FFC, tele=tele, mode=mode, consts=consts) # mode: 0 = the engine runs on the chip
    return {'413': c3(0x1940, 0x12A, 0x1A74, '413', 0x18D0, 0xD106), '413m3': c3(0x1942, 0x12C, 0x1A78, '413', 0x18D0, 0xD104), '413_0800': c3(0x197E, 0x12C, 0x1AB4, '413', 0x190C, 0),
        '413_609': dict(kind='frame', tele='413'), '413_177': dict(kind='frame', tele='413'),
        '404': c3(0x1978, 0x102, 0x1A84, '404', 0x1908, 0xC11A), '404ews': c3(0x1A80, 0x102, 0x1B84, '404', 0x1A0C, 0xDD1C), '484': c3(0x1A80, 0x102, 0x1B84, '404', 0x1A0C, 0xDD1C),
        'ms40_0': dict(kind='frame', tele='ms40', chunks=[[0xDDFE, 0xECC4, 0x0E00], [0xF29E, 0xF39E, 0x1CC6]]),
        'ms40_1': dict(kind='frame', tele='ms40', chunks=[[0xCDD8, 0xDBB8, 0x0E00]])}.get(id, dict(kind='r'))
def block(id, title, engine, code, start, end, sums, sign, same, ref, maps, shift=0, desc=0):
    """same: byte ranges that must equal the reference image, or the tables would be shown at wrong places."""
    d = I[id]; ids = [m['id'] for m in maps]; assert len(ids) == len(set(ids)), id; dirat = same[0][0]
    if id.startswith('ms40'):
        v = [w(d, same[0][0] + 2*i) for i in range(16)]
        same = same + [(l, 2 + 2*w(d, l)) for l in v[4:14]] + [(m['addr'] - 2*len(m['axes']), 2*len(m['axes'])) for m in maps if m['id'] < 2000] + [(a['at'] - (2 if a['enc'] == 'word' else 1), 1) for m in maps for a in m['axes'] if 'at' in a]
    else: same = same + [(a['at'] - 1, 1) for m in maps for a in m['axes'] if 'at' in a] # the cell itself is data: 400 1703622 uses another one in table 76
    same = sorted({tuple(x) for x in same})
    for m in maps:
        assert start <= m['addr'] and m['addr'] + m['rows']*m['cols']*m['bits']//8 <= end, (id, m['id'])
        assert len(m['axes'][0]['raw']) == m['rows'] and (m['cols'] == 1 or len(m['axes'][1]['raw']) == m['cols']), (id, m['id'])
    if len(d) == 65536 and not id.startswith('ms40'):
        seen = bytearray(end - start)
        for m in maps:
            for q in range(m['addr'], m['addr'] + m['rows']*m['cols']*m['bits']//8): seen[q-start] = 1
            for a in m['axes']:
                if 'at' in a: seen[a['at']-2-start:a['at']-start+len(a['raw'])] = b'\1'*(len(a['raw']) + 2)
        assert all(seen), (id, 'without a name', [hex(start+i) for i, q in enumerate(seen) if not q][:20])
    if id.startswith('ms40'):
        seen = bytearray(end - start)
        def mark(a, n): assert start <= a and a + n <= end; seen[a-start:a-start+n] = b'\1'*n
        for m in maps:
            n = m['rows']*m['cols']*m['bits']//8; assert not any(seen[m['addr']-start:m['addr']-start+n]), (id, m['id'], 'two names'); mark(m['addr'], n)
        for a, n in same:
            if start <= a < end: mark(a, n) # the addresses of the axes in front of each table, the counts of the axes
        for m in maps:
            for a in m['axes']:
                if 'at' in a: mark(a['at'] - (2 if a['enc'] == 'word' else 1), len(a['raw'])*(2 if a['enc'] == 'word' else 1) + (2 if a['enc'] == 'word' else 1))
        if id == 'ms40_1':
            for r in sums: mark(r['a'], 2) if start <= r['a'] < end else None # where the section ends
        left = [start+i for i, q in enumerate(seen) if not q]
        assert all(d[a] in (0, 255) for a in left), (id, 'without a name', [hex(a) for a in left if d[a] not in (0, 255)][:20]) # what is left only fills the space up to an even address
    return dict(id=id, title=title, engine=engine, code=code, size=len(d), base=shift, start=start, end=end, sums=sums, sign=sign, same=same, ref=ref, refCode=id != '413_0800', dir=dirat, proto=proto(id), cells=CELL if len(d) == 65536 and not id.startswith('ms40') else {}, desc=desc, maps=maps)
def stock():
    d, out = I['7951'], []
    for i, b in base.items():
        axes = b['axes']
        if i <= 99:
            at, axes = b['addr'] - sum(len(a['raw']) + 2 for a in b['axes']), []
            for q in b['axes']: a, at = steps(d, at); assert (a['var'], a['raw']) == (q['var'], q['raw']), i; axes.append(a)
        out.append({**b, 'axes': axes})
    return sorted(out, key=lambda m: (MAIN.index(m['id']) if m['id'] in MAIN else 999, m['id']))
# ---------------------------------------------------------------- Siemens MS41: 256 KB, no image in this repository: places, sizes and scales stand in docs/blocks/maps_ms41.json, names in names41.py
# MS41.3 is a second program for the same box, by another author. What it took over from BMW keeps number, name and note of 1429861 ("like"), the rest is named in names41_3.py.
# The four American programs: files only. Their tables are those of 1429861 under the same names, the rev limits of 1406464 have the names of MS41.3.
MS41US = {'0941': ('Siemens MS41.1', '1432402', 'M52 B28, США'), '0942': ('Siemens MS41.1', '1430144', 'M52 B28, США'), '0960': ('Siemens MS41.1', '1437806', 'M52 B28, США'), '0912': ('Siemens MS41.2', '1406464', 'S52 B32, США')}
def ms41(late=False, us=None):
    late = late or bool(us)
    J = next(x for x in json.load(open(root/'docs/blocks/maps_ms41_us.json', encoding='utf-8'))['versions'] if x['id'] == us) if us else json.load(open(root/'docs/blocks'/('maps_ms41_3.json' if late else 'maps_ms41.json'), encoding='utf-8')); C, out, shape = 0x14000, [], []
    F = lambda a: C + a if a < 0x4000 else 0x10000 + a - 0x4000 # the place in the file: the box sees the two 16 KB pages the other way round
    names = {a: x for a, *x in list(N41.rows(N41.T)) + list(N41.rows(N41.N))}; own = {a: (g, '', t, q) for a, g, t, q in N413.rows()}; le = lambda v: (v & 0xFFFF).to_bytes(2, 'little').hex(); order = {}
    def ax(p):
        a = J['axes'][str(p)]
        return dict(var='N', t=a['t'], k=a['k'], b=a['b'], dec=a['dec'], at=F(a['at']), enc='word' if a['bits'] == 16 else 'byte', raw=[0]*a['n'], no='%04X' % p, cell=a['cell'], **({'sgn': True} if a.get('sgn') else {}))
    for x in J['tables']:
        a = x['at']; like = x.get('like', None if late else a); one = x['rows']*x['cols'] == 1; moved = late and not us and like in N413.GROWN
        if like is None: group, main, title, note = own.pop(a); i = 40000 + a
        else:
            group, main, title, note = names.pop(like); i = 20000 + like
            if late and like in N413.RENAMED and us in (None, '0912'): title, note = N413.RENAMED[like]
        axes = ONE() if one else [dict(var='MAF5', raw=list(range(256)))] if x['axes'] == ['meter'] else [ax(p) for p in x['axes']]
        assert one or x['axes'] == ['meter'] or [J['axes'][str(p)]['n'] for p in x['axes']] == ([x['rows'], x['cols']] if len(x['axes']) == 2 else [max(x['rows'], x['cols'])]), x
        if not one and x['axes'] != ['meter'] and like is not None and not moved:
            for n, p in enumerate(x['axes']): shape.append(dict(at=F(a - 2 - 2*n), hex=le(p)))
        if main: order[i] = N41.ORDER.index(like)
        out.append(entry(i, F(a), x['rows'], x['cols'], x['bits'], axes, title, N41.G[group], main, 'vm' if not us and like in (N413.PROVED if late else N41.PROVED) else 'xdf', x['scale'], note, no='', **(dict(const=True) if one and not main else {})))
    assert late or not names, names
    assert not late or us or not own, own
    for p, a in J['axes'].items(): shape.append(dict(at=F(int(p)), hex=le(a['n']) if a['at'] - int(p) == 2 else '%02x' % a['n']))
    for w_, word, note in (('inc', 'прибавка за сбой', 'На сколько растёт счётчик при каждой неверной проверке.'), ('max', 'предел', 'Код записывается, когда счётчик дошёл до этого числа.')):
        for nm, at in J['faults'].items():
            if w_ in at: out.append(entry((50000 if late else 20000) + at[w_], F(at[w_]), 1, 1, 8, ONE(), f'Счётчик ошибки: {N41.FAULT[nm]}, {word}', N41.G['E'], 0, 'xdf', S(1, 'раз'), note, no='', const=True))
    sums = [dict(a=F(a), b=F(b), at=F(b), hi=False, seed=C + 14) for a, b in J['sections']]
    shape += [dict(at=F(a), hex=le(b)) for a, b in J['sections']]
    first = []
    for m in sorted(out, key=lambda m: order.get(m['id'], 999)):
        if m['main'] and m['group'] not in first: first.append(m['group'])
    maps = sorted(out, key=lambda m: (not m['main'], first.index(m['group']) if m['main'] else 0, order.get(m['id'], 0), m['id'])); ids = [m['id'] for m in maps]; assert len(ids) == len(set(ids))
    lo, hi = (C, C + J['sections'][-1][1] + 2) if us else (0x10000, 0x18000) if late else (C, C + 0x2D4C); used = {}
    for m in maps:
        assert lo <= m['addr'] and m['addr'] + m['rows']*m['cols']*m['bits']//8 <= hi - 2
        for q in range(m['addr'], m['addr'] + m['rows']*m['cols']*m['bits']//8): assert q not in used, (hex(q), m['title'], used[q]); used[q] = m['title']
    if us:
        t, code, engine = MS41US[us]
        return dict(id='ms41_' + code, title=f'{t}, программа {code}', engine=engine, code=code, size=0x40000, base=0, start=lo, end=hi, sums=sums, sign=J['sign'], same=[], shape=sorted(shape, key=lambda s: s['at']), **({'program': J['program']} if 'program' in J else {}), ref='Файл, каким его открыли', refCode=False, dir=0,
                    proto=dict(kind='file', name=t), cells={}, desc=0, part=dict(at=[[0x14000, 0x4000], [0x10000, 0x2000]], sign=0x0C, hex=us.encode().hex()), maps=maps)
    return dict(id='ms41_3' if late else 'ms41', title='Siemens MS41.3' if late else 'Siemens MS41', engine='M52 B20, B25 и B28', code='SHINDE1, основа 1406464' if late else '1429861', size=0x40000, base=0, start=lo, end=hi, sums=sums, sign=J['sign'], same=[], shape=sorted(shape, key=lambda s: s['at']), program=J['program'], ref='Файл, каким его открыли', refCode=False, dir=0,
                proto=dict(kind='frame', tele='ms41', knock=[0xFB26, 0, 6], watch=J['watch'], chunks=live41.chunks('ms41_3' if late else 'ms41')), cells={}, desc=0, part=dict(at=[[0x14000, 0x4000], [0x10000, 0x2000]], sign=0x33B4, hex=b'SHINDE1'.hex() if late else ''), maps=maps)
# ---------------------------------------------------------------- Siemens MS43 and MS42: 512 KB, files only. Places, sizes, scales and labels stand in docs/blocks/maps_ms43.json and maps_ms42.json, names in names4x.py
MS4X = dict(ms43=('Siemens MS43', 'M54 B22, B25 и B30, часть M52TU', '430069'), ms43_430056=('Siemens MS43, программа 430056', 'M54 B22, B25 и B30', '430056'), ms43_430055=('Siemens MS43, программа 430055', 'M54 B22, B25 и B30', '430055'),
            ms43_430037=('Siemens MS43, программа 430037', 'M54 B22, B25 и B30, первые', '430037'), ms43_430064=('Siemens MS43, программа 430064', 'M54 B22, B25 и B30', '430064'), ms43_430066=('Siemens MS43, программа 430066', 'M54 B22, B25 и B30', '430066'), ms43_430070=('Siemens MS43, программа 430070', 'M54 B22, B25 и B30 в Z4 (E85)', '430070'), ms42=('Siemens MS42', 'M52TU B20, B25 и B28', '0110C6'), ms42_0110AD=('Siemens MS42, программа 0110AD', 'M52TU B20, B25 и B28, ранняя', '0110AD'))
def ms4x(v):
    J = json.load(open(root/f'docs/blocks/maps_{v}.json', encoding='utf-8')); full, engine, code = MS4X[v]; new = not v.startswith('ms42'); C = 0x70000 if new else 0x48000; le = lambda x, n: x.to_bytes(n, 'little').hex(); out, order = [], {}
    def ax(p):
        a = J['axes'][str(p)]
        return dict(var='N', t=a['t'], k=a['k'], b=a['b'], dec=a['dec'], at=C + a['at'], enc='word' if a['bits'] == 16 else 'byte', raw=[0]*a['n'], no='%04X' % p, **({'sgn': True} if a.get('sgn') else {}))
    plain = lambda n, t: dict(var='N', t=t, k=1, b=1, raw=list(range(n)))
    for x in J['tables']:
        l = x['label']; g, main, title, note = N4X.name(l, [x['cat']]); one = x['rows']*x['cols'] == 1; i = 100000 + x['at']
        axes = ONE() if one else [dict(var='MAF5', raw=list(range(256)))] if x['axes'] == ['meter'] else [plain(x['rows'], 'Строка')] + ([plain(x['cols'], 'Столбец')] if x['cols'] > 1 else []) if x['axes'] == ['plain'] else [ax(p) for p in x['axes']]
        if main: order[i] = N4X.ORDER.index(l)
        std = x.get('full', l); out.append(entry(i, C + x['at'], x['rows'], x['cols'], x['bits'], axes, f'{title} ({std})', N4X.G[g], main, 'xdf', x['scale'], note, no='', std=std, **(dict(const=True) if one and not main else {})))
    shape = [dict(at=C + int(p), hex=le(a['n'], a['at'] - int(p))) for p, a in J['axes'].items()] + J['records']; first = []
    for m in sorted(out, key=lambda m: order.get(m['id'], 9999)):
        if m['main'] and m['group'] not in first: first.append(m['group'])
    rank = {t: n for n, t in enumerate(N4X.G.values())}
    maps = sorted(out, key=lambda m: (not m['main'], first.index(m['group']) if m['main'] else rank[m['group']], order.get(m['id'], 0), m['title'].lower())); ids = [m['id'] for m in maps]; assert len(ids) == len(set(ids))
    end = J['sums'][-1]['parts'][-1][1] - (2 if new else 0); assert all(C <= m['addr'] and m['addr'] + m['rows']*m['cols']*m['bits']//8 <= end for m in maps)
    sums = [dict(a=s['parts'][0][0], b=s['parts'][-1][1], at=s['at'], hi=False, kind={'crc': 'c', 'add32': 'w'}[s['kind']], init=s['init'], parts=s['parts']) for s in J['sums']]
    return dict(id=v, title=full, engine=engine, code=code, size=0x80000, base=0, start=C, end=end, sums=sums, sign=J['sign'], same=[], shape=sorted(shape, key=lambda s: s['at']), **(dict(program=dict(sha=J['program']['sha'], parts=[[a, b - a] for a, b in J['program']['parts']])) if 'program' in J else {}),
                ref='Файл, каким его открыли', refCode=False, dir=0, proto=dict(kind='file', mass=True, name=full.split(',')[0]), cells={}, desc=0, part=dict(at=[[C, 0x10000 if new else 0x8000]], sign=0x42, hex=(code + '.DAT').encode().hex()), maps=maps)
# ---------------------------------------------------------------- Bosch Motronic 1.3 and 1.7 of the four-cylinders M40, M42 and M43: 32 KB (one of them 64 KB), files only. Places in docs/blocks/maps_m17.json, names in names17.py
M17 = dict(m13_157=('Motronic 1.3, 0 261 200 157', 'M40 B18 в E30', '1267356165'), m13_157b=('Motronic 1.3, 0 261 200 157, ранние', 'M40 B18 в E30', '1267355610 и 5693'),
           m17_520a=('Motronic 1.7, 0 261 200 520', 'M40 B18 в E36', '1267356571 и 6585'), m17_520b=('Motronic 1.7, 0 261 200 520, поздний', 'M40 B18 в E36', '1267357066'), m17_522=('Motronic 1.7, 0 261 200 522', 'M40 B16 в E36', '1267357112 и 7067'),
           m17_175a=('Motronic 1.7, 0 261 200 175', 'M42 B18 в E30', '1267356214'), m17_175b=('Motronic 1.7, 0 261 200 175', 'M42 B18 в E30', '1267356346'), m17_175c=('Motronic 1.7, 0 261 200 175', 'M42 B18 в E30', '1267356378'),
           m17_950=('Motronic 1.7, 0 261 200 950 и 990', 'M42 B18 в E36', '1267357068, 7070 и 7108'), m17_590=('Motronic 1.7 / 1.7.2, 0 261 203 281, 282, 357 и 590', 'M42 B18 в E36', '1267357626, 7913, 7927 и 7969'), m17_590b=('Motronic 1.7 / 1.7.2, 0 261 203 357 и 590, поздние', 'M42 B18 в E36', '1267358596 и 8597'),
           m17_276=('Motronic 1.7.2, 0 261 203 276 и 277', 'M43 B16 и B18 в E36', '1267357914, 7981 и 7982'), m17_660=('Motronic 1.7.3, 0 261 203 660 и 661', 'M43 B16 и B18 в E36', '1267355934, 8700 и 8788'),
           m17_352=('Motronic 1.7, 0 261 200 352', 'M70 B50 V12 (750i, 850i), два блока на мотор', '1267356566'), m171_069=('Motronic 1.7.1, 0 261 203 069', 'S70 B56 V12 (850CSi), два блока на мотор', '1267357954'))
# The blocks whose program runs on the bench: engine of tools/worker12/m17.inc (more than one: by the Bosch number in the file) and what it has to know of the inputs. The late ones wait for the immobiliser and are not here.
BENCH17 = dict(m13_157=('m40b18', '13c'), m13_157b=('m40b18', '13'), m17_520a=('m40b18', '17h'), m17_522=('m40b16', '17h'), m17_175a=('m42', '17'), m17_175b=('m42', '17'), m17_175c=('m42', '17'), m17_950=('m42', '17h'), m17_590=('m42', '17h'), m17_276=('m43b16', '17h', {'0261203277': 'm43b18'}))
def m17():
    out = []; place = lambda L, t: next(x['at'] for x in L['items'] if x['t'] == t)
    for L in json.load(open(root/'docs/blocks/maps_m17.json', encoding='utf-8'))['layouts']:
        maps, order, shape = [], {}, []
        for x in L['items']:
            g, main, title, note, n = N17.name(x['t']); axes = []
            if L.get('label') and x['u'] == 'raw' and not x['t'].startswith('Map '): note = (note + ' ' if note else '') + N17.RAW12
            if L.get('unread'): note = (note + ' ' if note else '') + N17.UNREAD
            if x.get('from17'): note = (note + ' ' if note else '') + N17.FROM17
            one = x['rows']*x['cols'] == 1
            if title is None: title = f"Не разобрано, таблица {int(x['t'][4:7])}: " + ' и '.join(N17.VAR.get(a[3], 'ячейка %02X' % a[1]) for a in x['ax'])
            for a in x['ax']:
                if isinstance(a, dict): axes.append(dict(var='N', t={'Engine speed, rpm': 'Обороты, об/мин', 'Sensor reading from': 'Сигнал расходомера от, числа ЭБУ'}.get(a['t'], 'Прибавить к началу участка'), k=a['k'], b=a['b'], raw=list(range(a['n'])))); continue
                at, cell, cnt, nm = a; t, k, b, dec = N17.AX.get(nm, ('Ячейка ЭБУ %02X, числа ЭБУ' % cell, 1, 0, 0)); shape.append(dict(at=at - 2, hex='%02x%02x' % (cell, cnt))); axes.append(dict(var='N', t=t, k=k, b=b, dec=dec, at=at, raw=[0]*cnt, no='%02X' % cell))
            rows, cols = x['rows'], x['cols']
            if rows == 1 and cols > 1: rows, cols = cols, 1
            s, u = x['s'], x['u']; unit = {'rpm': 'об/мин', 'factor': '×', 'raw': 'число ЭБУ', '° BTDC': '°', '° change': '°', '° retard': '° позже', 'rpm added': 'об/мин', 'share': '×'}.get(u, u)
            scale = dict(k=1, b=0, unit=unit, dec=0, inv=s) if not isinstance(s, list) else None if u == 'raw' and not x.get('sgn') else dict(k=s[0], b=s[1], unit=unit, dec=2 if unit == '×' else 1 if '°' in unit else 0, **({'sgn': True} if x.get('sgn') else {}))
            i = 100000 + x['at']; order[i] = n; maps.append(entry(i, x['at'], rows, cols, 8, ONE() if one else axes, title if n == 9999 else f"{title} ({x['t']})", g, main, 'none' if g == N17.X and n == 9999 else 'xdf', scale, note, no='', std=x['t'], **(dict(const=True) if one and not main else {})))
        assert len({m['title'] for m in maps}) == len(maps); first = []; lead = [N17.F, N17.Z, N17.I, N17.P, N17.S]
        for m in sorted(maps, key=lambda m: order[m['id']]): m['group'] in first or first.append(m['group'])
        rank = {g: n for n, g in enumerate(lead + [g for g in first if g not in lead])}; maps.sort(key=lambda m: (not m['main'], rank[m['group']], order[m['id']], '(основной)' not in m['title'], m['title']))
        full = L['size'] == 0x10000; title, engine, code = M17[L['id']]; label = L.get('label', 0x1F00)
        sums = [dict(a=0, b=0xFF00, at=0xFF00, hi=True)] if full else [dict(a=0, b=0x8000, at=label, hi=True, init=0xB51F, parts=[[0, label], [0x2000, 0x8000]])]
        out.append(dict(id=L['id'], title=title, engine=engine, code=code, size=L['size'], base=0, start=L['start'], end=L['end'], sums=sums, sign=[dict(at=a, hex=h) for a, h in L.get('sign') or [L['dir']]], same=[], shape=sorted(shape, key=lambda s: s['at']), **(dict(program=dict(sha=' '.join(L['program']['sha']), parts=[[a, b - a] for a, b in L['program']['parts']])) if 'program' in L else {}),
                        ref='Файл, каким его открыли', refCode=False, dir=0, proto=dict(kind='file', name=title.split(',')[0].replace('Motronic', 'Bosch Motronic')), cells={}, desc=0, **(dict(bench17=dict(engine=BENCH17[L['id']][0], kind=BENCH17[L['id']][1], meter=place(L, 'Air Flow Meter - Factors'), dead=place(L, 'Fuel - Injector Dead Time'), **(dict(by=BENCH17[L['id']][2]) if len(BENCH17[L['id']]) > 2 else {}))) if L['id'] in BENCH17 else {}), maps=maps))
    return out
# ---------------------------------------------------------------- Bosch BMS43 and BMS46, the late blocks of M43: files only. Places in docs/blocks/maps_bms.json, names in namesbms.py
BMS = dict(bms46_f000=('Bosch BMS46', 'M43TU B16 и B19 в E46 и поздних E36', 'F000', 0x8040, 0xFFFA), bms46_ef00=('Bosch BMS46, программа EF00', 'M43TU B16 и B19', 'EF00', 0x8040, 0xFFFA), bms46_d100=('Bosch BMS46, программа D100', 'M43TU B16 и B19', 'D100', 0x8040, 0xFFFA), bms43=('Bosch BMS43', 'M43 B16 и B18 в поздних E36 и Z3', 'BE00', 0x2000, 0x45E4))
def bms():
    out, J = [], json.load(open(root/'docs/blocks/maps_bms.json', encoding='utf-8'))
    for L in J['layouts']:
        title, engine, code, lo, hi = BMS[L['id']]; maps, order, shape = [], {}, []; idle = NB.IDLE
        for x in L['items']:
            if x['at'] >= hi: continue # three sensor curves of BMS46 stand in the program, not among the settings
            t = x['t']; one = not x['ax']; w16 = x['w'] == 2; unk = t.startswith('Unidentified')
            un = lambda a, sep=', ': f"{NB.AX.get(a[2], 'Ячейка ЭБУ ' + a[2][6:] if a[2].startswith('RAM') else a[2])}{sep}{NB.UNIT.get(a[5], a[5]) or 'числа ЭБУ'}"
            if unk: g, main, ru, note, n = NB.G['X'], False, f"Не разобрано, {'%04X' % x['at']}: " + ' и '.join(NB.AX.get(a[2], 'ячейка ' + a[2][6:]).lower() for a in x['ax']), 'Что делает эта таблица, пока не разобрано. Числа сырые, как в файле.', 9999
            else: g, main, ru, note, n = NB.R[t]
            k, b, u = x['z'][1:]; unit = NB.UNIT.get(u, u); scale = None if k == 1 and b == 0 and not unit else S(k, unit or 'число ЭБУ', x.get('dec', 0 if unit in ('об/мин', '°C', 'км/ч', 'мг', 'Н·м') or not unit or k >= 1 else 1 if unit in ('%', '°') else 3), b)
            if t in idle: scale = S(10, 'об/мин')
            axes = [dict(var='N', t=un(a), k=a[3], b=a[4], dec=0 if a[3] >= .3 else 1 if a[3] > .01 else 3, at=a[0], enc='word' if w16 else 'byte', raw=[0]*a[1], no='', **({'be': True} if w16 else {})) for a in x['ax']]
            if not one: shape.append(dict(at=x['h'][0], hex=x['h'][1].lower()))
            i = 100000 + x['at']; order[i] = n; maps.append(entry(i, x['at'], x['rows'], x['cols'], 16 if w16 else 8, ONE() if one else axes, ru if unk else f'{ru} ({t})', g, main, 'none' if unk else 'code' if t in idle else 'xdf', scale, note, no='', std=t, **(dict(be=True) if w16 else {}), **(dict(const=True) if one and not main else {})))
        assert len({m['title'] for m in maps}) == len(maps), L['id']; rank = {g: n for n, g in enumerate(NB.LEAD)}
        maps.sort(key=lambda m: (not m['main'], rank[m['group']], order[m['id']], m['title'])); sums = [dict(a=s['parts'][0][0], b=s['parts'][-1][1], at=s['at'], hi=True, kind='c', init=0, parts=s['parts']) for s in L['sums']]
        out.append(dict(id=L['id'], title=title, engine=engine, code=code, size=L['size'], base=0, start=lo, end=hi, sums=sums, sign=[dict(at=L['sign'][0], hex=L['sign'][1])], same=[], shape=sorted(shape, key=lambda s: s['at']), ref='Файл, каким его открыли', refCode=False, dir=0,
                        proto=dict(kind='file', mass=L['id'] != 'bms43', name='Bosch BMS'), cells={}, desc=0, **(dict(windows=[[0x8000, 0x8000], [0x8010, 0x8000]]) if L['id'] != 'bms43' else {}), maps=maps))
    return out
# ---------------------------------------------------------------- Bosch M5.2 (M44 and M62), files only. Facts in docs/blocks/maps_m52.json, names in names_m52.py. Checksums CRC-16/XMODEM.
M52 = dict(m52_40=('0 261 203 667 (ПО 40)', 'M44 (318is, 318ti, Z3), Европа'), m52_34=('0 261 203 667 (ПО 34)', 'M44 (318ti Compact), Европа'), m52_23=('0 261 203 667 и 668 (ПО 23)', 'M44 (318is, 318ti, Z3 1.9), США'),
           m52_474_30=('0 261 203 474 (ПО 30)', 'M62 (540i, 740i)'), m52_474_25=('0 261 203 474 (ПО 25)', 'M62 (540i, 740i)'), m521_467=('0 261 204 467 (ПО 38)', 'M62 (540i, 740i), 1998'))
def m52():
    out = []
    for L in json.load(open(root/'docs/blocks/maps_m52.json', encoding='utf-8'))['layouts']:
        maps, order, shp = [], {}, {}; num, engine = M52[L['id']]
        for x in L['items']:
            g, main, ru, note, n = N52.name(x['t']); one = x['rows']*x['cols'] == 1; axes = []
            if x.get('how'): note = (note + ' ' if note else '') + (N52.FROM44 if x['how'] == 'code' else N52.FROM44T)
            for a in x['ax']:
                if isinstance(a, dict):
                    t = {'Volts': 'Сигнал расходомера, В', 'Volts, added to the row': 'Прибавить к строке, В', 'Engine speed, rpm': 'Обороты, об/мин', 'Cylinder': 'Цилиндр'}.get(a['t'], 'Номер')
                    q = [float(v) if v.replace('.', '').isdigit() else i + 1 for i, v in enumerate(a['lab'])]
                    # Exact M44 XDF generator uses i*80/256 and i*5/256, not a slope inferred from rounded labels.
                    # The M62 maps are transferred by shape, so do not extend this qualification to them.
                    if L['id'] in ('m52_23', 'm52_34', 'm52_40') and x['t'] == 'MAF Scaling':
                        k = {'Volts': 80/256, 'Volts, added to the row': 5/256}[a['t']]
                        assert len(q) == 16 and all(abs(v - i*k) <= .005000001 for i, v in enumerate(q))
                        axes.append(dict(var='N', t=t, k=k, b=0, dec=4, raw=list(range(16))))
                    else:
                        k = round((q[-1] - q[0])/(len(q) - 1), 6 if 'В' in t else 0)
                        axes.append(dict(var='N', t=t, k=k, b=q[0], dec=2 if t.endswith(' В') else 0, raw=list(range(len(q)))))
                    continue
                at, cell, cnt, nm = a; t, k, b, dec = N52.axis(nm, cell); h = '%02x%02x' % (cell, cnt); assert shp.get(at - 2, h) == h, (L['id'], a); shp[at - 2] = h
                axes.append(dict(var='N', t=t, k=k, b=b, dec=dec, at=at, raw=[0]*cnt, no='%02X' % cell))
            rows, cols = x['rows'], x['cols']
            if rows == 1 and cols > 1: rows, cols = cols, 1
            if ru is None: ru = f"Не разобрано, таблица {int(x['t'][4:7])}: " + ' и '.join(N52.WORD.get(a[3], 'ячейка %02X' % a[1]) for a in x['ax'])
            k, b = x['s']; du, ddec = N52.UNIT.get(x['u'], ('число ЭБУ', 0)); scale = S(k, du, ddec, b) if x['u'] not in ('raw', 'decimal') and not x['u'].startswith('raw') else None
            if L['id'] in ('m52_23', 'm52_34', 'm52_40') and x['t'] == 'MAF Scaling':
                assert (rows, cols, x['bits'], k, b, x['u']) == (16, 16, 16, .212, 0.0, 'kg/h')
                scale = S(k, du, 2, b)
                note += ' M44: по закреплённому XDF b30599e напряжение (16×строка+столбец)×5/256 В, расход RAW_LE16×0,212 кг/ч. Это шкала описания, не физически измеренная характеристика датчика.'
            i = 100000 + x['at']; order[i] = n
            maps.append(entry(i, x['at'], rows, cols, x['bits'], ONE() if one else axes, ru if n == 9999 else f"{ru} ({x['t']})", g, main, 'none' if n == 9999 else 'xdf', scale, note, no='', std=x['t'], **(dict(const=True) if one and not main else {})))
        assert len({m['title'] for m in maps}) == len(maps), L['id']; rank = {grp: k for k, grp in enumerate(N52.LEAD)}
        maps.sort(key=lambda m: (not m['main'], rank[m['group']], order[m['id']], m['title']))
        out.append(dict(id=L['id'], title=('Bosch M5.2.1, ' if L['id'].startswith('m521') else 'Bosch M5.2, ') + num, engine=engine, code=f"{L['hw']}, ПО {L['sw']}", size=L['size'], base=0, start=L['start'], end=L['end'],
                        sums=[dict(a=s['a'], b=s['b'], at=s['at'], hi=s['hi'], kind='x', init=0) for s in L['sums']], sign=[dict(at=a, hex=h) for a, h in L['sign']], same=[], shape=[dict(at=a, hex=h) for a, h in sorted(shp.items())],
                        ref='Файл, каким его открыли', refCode=False, dir=0, proto=dict(kind='file', name='Bosch M5.2.1' if L['id'].startswith('m521') else 'Bosch M5.2'), cells={}, desc=0, maps=maps))
    return out
# ---------------------------------------------------------------- Bosch ME7.2 (M62TU), files only: the whole chip, 512 KB, or its page of settings, 64 KB. Facts in docs/blocks/maps_me72.json, names in names_me72.py. The file names itself what its checksums count.
ME72 = dict(me72_6901=('Bosch ME7.2, программа 6901', 'M62TU B44 (540i, 740i, X5 4.4i)', '0 261 207 106, программа 6901I41D'), me72_6901b=('Bosch ME7.2, программа 6901, вариант 2412', 'M62TU B44 (540i, 740i, X5 4.4i)', '0 261 207 106, программа 69012412'),
            me72_6901is=('Bosch ME7.2, программа 6901 для 4.6is', 'M62TU B46 (X5 4.6is)', '0 261 207 106, программы 6901M411 и 6901W412'), me72_5a01=('Bosch ME7.2, программа 5A01', 'M62TU (540i, 740i, X5 4.4i)', '0 261 204 620, программа 5A01241D'),
            me72_0057=('Bosch ME7.2, программа 0057', 'M62TU, 1999', '0 261 204 620, программа 00570124'), me72_0055=('Bosch ME7.2, программа 0055', 'M62TU', '0 261 204 620, программа 00550024'), me72_0019=('Bosch ME7.2, программа 0019', 'M62TU, 1998–1999', '0 261 204 620, программа 00190269'), me72_0018=('Bosch ME7.2, программа 0018', 'M62TU B44 (X5 4.4i), первые', '0 261 204 620, программа 001800F4'))
def me72():
    out, rel = [], 0x800000
    for L in json.load(open(root/'docs/blocks/maps_me72.json', encoding='utf-8'))['layouts']:
        title, engine, code = ME72[L['id']]; maps, order = [], {}
        for x in L['items']:
            g, main, ru, note, n = N72.R[x['t']]; one = x['rows']*x['cols'] == 1; axes = []
            for at, bits, cnt, nm, k, b in x['ax']:
                t, dec = N72.AX[nm]
                if at is None: k, b, r0 = {'Volts': (5/32, 0, 0), 'Volts+': (5/512, 0, 0)}.get(nm, (1, 0, 1)); axes.append(dict(var='N', t=t, k=k, b=b, dec=dec, raw=list(range(r0, r0 + cnt)))); continue
                axes.append(dict(var='N', t=t, k=k, b=b, dec=dec, at=at, enc='word' if bits == 16 else 'byte', raw=[0]*cnt, no=''))
            rows, cols = x['rows'], x['cols']
            if rows == 1 and cols > 1: rows, cols = cols, 1
            (k, b), (unit, dec) = x['s'], N72.UNIT.get(x['u'], ('число ЭБУ', 0)); scale = None if x['u'] == 'raw' else dict(S(k, unit, dec, b), **({'sgn': True} if x.get('sgn') else {}))
            i = 100000 + x['at']; order[i] = n; maps.append(entry(i, x['at'], rows, cols, x['bits'], ONE() if one else axes, f"{ru} ({x['t']})", g, main, 'xdf', scale, note, no='', std=x['t'], **(dict(const=True) if one and not main else {})))
        assert len({m['title'] for m in maps}) == len(maps), L['id']; rank = {g: n for n, g in enumerate(N72.LEAD)}; maps.sort(key=lambda m: (not m['main'], rank[m['group']], order[m['id']]))
        sums = [dict(a=0x10000, b=0x1FC04, at=a + 8, hi=False, kind='m', rel=rel, parts=[]) for a in (0x17C8C, 0x1EAE6, 0x1EAF6, 0x1EB06, 0x1EB16)] + [dict(a=0x10000, b=0x1FC04, at=0x1FC0E, hi=False, kind='z', rel=rel, parts=[])]
        out.append(dict(id=L['id'], title=title, engine=engine, code=code, size=0x80000, base=0, start=0x10000, end=0x20000, sums=sums, sign=[dict(at=a, hex=h) for a, h in L['sign']], same=[], shape=[dict(at=a, hex=h) for a, h in L['shape']],
                        ref='Файл, каким его открыли', refCode=False, dir=0, proto=dict(kind='file', name='Bosch ME7.2'), cells={}, desc=0, windows=[[0x10000, 0x10000]], maps=maps))
    return out
# ---------------------------------------------------------------- Siemens MS45 (late M54), files only: the outer chip, 1 MB, or the settings alone, 116 KB. Facts in docs/blocks/maps_ms45.json, names in names_ms45.py. The high byte comes first everywhere.
MS45 = {'4570LO00': ('Siemens MS45.1, программа 4570LO', 'M54 B30 (330i, Z4), поздний'), '4570LM00': ('Siemens MS45.1, программа 4570LM', 'M54 B25 (325i), поздний'), '4570LN00': ('Siemens MS45.1, программа 4570LN', 'M54 B30 (330i, Z4), поздний'), '4560BO00': ('Siemens MS45.0, программа 4560BO', 'M54 B22, B25 и B30 (E60, E65, E83, E53), поздний'),
        '4560BN00': ('Siemens MS45.0, программа 4560BN', 'M54 B22, B25 и B30 (E60, E65), поздний'), '4560BL30': ('Siemens MS45.0, программа 4560BL30', 'M54 B25 (X3 2.5i), поздний'), '4560BL00': ('Siemens MS45.0, программа 4560BL00', 'M54 B30 (X5 3.0i, X3 3.0i), поздний')}
def ms45():
    J = json.load(open(root/'docs/blocks/maps_ms45.json', encoding='utf-8')); C, out = 0x40000, []
    for L in J['families']:
        title, engine = MS45[L['id']]; maps, order, shape = [], {}, {}
        for x in J['tables']:
            g, main, ru, note, n = N45.R[x['std']]; at = L['at'][x['std']]; one = x['rows']*x['cols'] == 1; rows, cols, use = x['rows'], x['cols'], [a for a in 'yx' if a in x]; axes = []
            for a in use:
                cnt, bits, k, b, u = x[a]; t, dec = N45.AXOWN.get((x['std'], a)) or N45.AX[u]; p = C + at[a]; w = bits//8
                axes.append(dict(var='N', t=t, k=k, b=b, dec=dec, at=p, enc='word' if w == 2 else 'byte', raw=[0]*cnt, no='', **({'be': True} if w == 2 else {}))); shape[p - w] = cnt.to_bytes(w, 'big').hex()
            if x['std'] == 'id_maf_tab': axes = [dict(var='N', t='Напряжение, В', k=5/16, b=0, dec=2, raw=list(range(16)), no=''), dict(var='N', t='плюс, В', k=5/256, b=0, dec=2, raw=list(range(16)), no='')]
            elif not one: assert use, x
            if rows == 1 and cols > 1: rows, cols = cols, 1
            assert one or x['std'] == 'id_maf_tab' or [len(a['raw']) for a in axes] == ([rows, cols] if len(axes) == 2 else [rows]), x
            (k, b), (unit, dec) = x['s'], N45.OWN.get(x['std']) or N45.UNIT[x['u']]; i = 120000 + at['z']; order[i] = n
            maps.append(entry(i, C + at['z'], rows, cols, x['bits'], ONE() if one else axes, f"{ru} ({x['std']})", g, main, 'xdf', S(k, unit, dec, b), note, no='', std=x['std'], **({'be': True} if x['bits'] == 16 else {}), **(dict(const=True) if one and not main else {})))
        rank = {g: n for n, g in enumerate(N45.LEAD)}; maps.sort(key=lambda m: (not m['main'], rank[m['group']], order[m['id']])); assert len({m['id'] for m in maps}) == len(maps) == len({m['title'] for m in maps})
        sums = [dict(a=C + 0x240, b=C + 0x7C8, at=C + L['mo3'], hi=True, kind='o', parts=[]), dict(a=C + 0x200, b=C + 0x1D000, at=C + 0x100, hi=True, kind='q', parts=[])]
        out.append(dict(id='ms45_' + L['id'].lower(), title=title, engine=engine, code=L['id'] + 'S', size=0x100000, base=0, start=C, end=C + 0x1D000, sums=sums, sign=[dict(at=C + 0x13, hex=(L['id'] + 'S').encode().hex())], same=[], shape=[dict(at=a, hex=h) for a, h in sorted(shape.items())],
                        ref='Файл, каким его открыли', refCode=False, dir=0, proto=dict(kind='file', name=title.split(',')[0]), cells={}, desc=0, windows=[[C, 0x1D000]], maps=maps,
                        caution='Электронная подпись BMW не проверена: экспорт не подтверждает пригодность к программированию блока.'))
    return out
B = [
 block('7951', '0 261 200 405 и 403', 'M50B25', '1/153 1905', 0x6A00, 0x799C, hisum(I['7951'], 0x6A00, 0x799C), signs(I['7951'], (0x78CE, 2)), [(0x78CE, 200)], 'Сток 7951', stock(), 0x8000),
 block('400', '0 261 200 400', 'M50B20/B25', '1/153 1803', 0x6A00, 0x797C, hisum(I['400'], 0x6A00, 0x797C), signs(I['400'], (0x78B2, 2)), [(0x78B2, 196)], 'Заводская M50B25, 1735452', m31('400', 0x78B2, 0), 0x8000),
 block('403', '0 261 200 403 и ранний 405', 'M50B20/B25', '1/153 1902 и 1903', 0x6A00, 0x7980, hisum(I['403'], 0x6A00, 0x7980), signs(I['403'], (0x78B6, 2)), [(0x78B6, 196)], 'Заводская M50B25, 1735846', m31('403', 0x78B6, 0), 0x8000),
 block('413', '0 261 200 413', 'M50TU B25 с VANOS', '1/163 0701', 0xD002, 0xE7B0, hisum(I['413'], 0xD002, 0xE7B0), signs(I['413'], (0xFE14, 8)), [(0xE67E, 0x12C)], 'M50TU с отсечкой 6500',
       m33('413', 0xE67E, 0xD290, OWN, T413, DR, ORDER, consts(0xD030, 0xD032, 0xD036, 0xD038, SPEED(0xD094, 0xD095) + LATE(0xD03A, 0xD0BE) + FACTOR(0xD06A, 0xD03E))), desc=0xFE14),
 block('413_609', '0 261 200 413, ранний', 'M50TU B25 с VANOS, 1992–1993', '1267357609', 0xE002, 0xF7A6, hisum(I['413_609'], 0xE002, 0xF7A6), signs(I['413_609'], (0xFE14, 8)), [(0xF676, 0x12A)], 'Заводская 325i, 1703534',
       m33('413_609', 0xF676, 0xE294, OWN, T413, DR, ORDER, consts(0xE032, 0xE034, 0xE038, 0xE03A, SPEED(0xE098, 0xE099) + LATE(0xE03C, 0xE0C2) + FACTOR(0xE06C, 0xE040)), like='413', real=R609), desc=0xFE14),
 block('413_177', '0 261 200 413, самый ранний', 'M50TU B25 с VANOS, 1992', '1267357177', 0xE002, 0xF77C, hisum(I['413_177'], 0xE002, 0xF77C), signs(I['413_177'], (0xFE14, 8)), [(0xF650, 0x126)], 'Заводская 525i, 1992',
       m33('413_177', 0xF650, 0xE292, OWN, T413, DR, ORDER, consts(0xE032, 0xE034, 0xE038, 0xE03A, SPEED(0xE098, 0xE099) + LATE(0xE03C, 0xE0C2) + FACTOR(0xE06C, 0xE040)), like='413', real=R177), desc=0xFE14),
 block('413_0800', '0 261 200 413, поздний', 'M50TU B25 и S50B30 США', '1/163 0800', 0xD002, 0xE7C2, hisum(I['413_0800'], 0xD002, 0xE7C2), signs(I['413_0800'], (0xFE04, 8), (0xFFBE, 12)), [(0xE68E, 0x12E)], 'Заводская M50B25TU, 1427275',
       m33('413_0800', 0xE68E, 0xD292, OWNM3, T413, DR, ORDER + [1134], consts(0xD030, 0, 0xD034, 0xD036, LATE(0xD038, 0xD0BC) + FACTOR(0xD068, 0xD03C)), M3IDX, like='413m3'), desc=0xFE04),
 block('413m3', '0 261 203 506', 'M3 S50B30 США, строкеры', '4/607 0200', 0xD002, 0xE7BE, hisum(I['413m3'], 0xD002, 0xE7BE), signs(I['413m3'], (0xFE14, 8)), [(0xE68A, 0x12E)], 'Заводская M3, 506',
       m33('413m3', 0xE68A, 0xD28E, OWNM3, T413, DR, ORDER + [1134], consts(0xD030, 0, 0xD034, 0xD036, LATE(0xD038, 0xD0BC) + FACTOR(0xD068, 0xD03C)), M3IDX), desc=0xFE14),
 block('404', '0 261 200 404', 'M60B40, механика', '1/158 2401', 0xC000, 0xD148, hisum(I['404'], 0xC000, 0xD148), signs(I['404'], (0xFE14, 8)), [(0xD03E, 0x104)], 'Ваша M60B40 MT, отсечка 6948',
       m33('404', 0xD03E, 0xC2A8, OWN404, T404, DR404, ORDER404, consts(0xC032, 0xC034, 0xC038, 0xC03A))),
 block('404ews', '0 261 200 404 с EWS', 'M60B30, автомат', '1/158 2903', 0xDC00, 0xED60, hisum(I['404ews'], 0xDC00, 0xED60), signs(I['404ews'], (0xFDAE, 8), (0xFFBB, 12)), [(0xEC5C, 0x104)], 'M60B30 AT 1429304',
       m33('404ews', 0xEC5C, 0xDEAE, OWN404, T404, DR404, ORDER404, consts(0xDC34, 0xDC36, 0xDC3A, 0xDC3C))),
 block('484', '0 261 203 484', 'M60B30/B40 с EWS', '1/158 2902', 0xDC00, 0xED60, hisum(I['484'], 0xDC00, 0xED60), signs(I['484'], (0xFDAE, 8), (0xFFBB, 12)), [(0xEC5C, 0x104)], 'Заводская M60B30, 1427429',
       m33('484', 0xEC5C, 0xDEAE, OWN404, T404, DR404, ORDER404, consts(0xDC34, 0xDC36, 0xDC3A, 0xDC3C))),
 block('ms40_0', 'Siemens MS40.0', 'M50 B20', 'MS40.0', 0xDDD0, 0xF3A0, ranges40(I['ms40_0'], 0), signs(I['ms40_0'], (0x2000, 8)), [(0xFBE0, 32)], 'Исходный файл MS40.0', ms40('ms40_0', 0xE179)),
 block('ms40_1', 'Siemens MS40.1', 'M50TU B20 с VANOS', 'MS40.1', 0xCDA2, 0xE2DE, ranges40(I['ms40_1'], 1), signs(I['ms40_1'], (0x2000, 8)), [(0xFC90, 32)], 'Исходный файл MS40.1', ms40('ms40_1', 0xD10B)),
 ms41(), *(ms41(us=u) for u in MS41US), ms41(True), *(ms4x(v) for v in MS4X), *m17(), *bms(), *m52(), *me72(), *ms45(),
]
if __name__ == '__main__':
    json.dump(B, open(here/'blocks.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    from collections import Counter
    for b in B: print(b['id'], len(b['maps']), dict(Counter(m['proof'] for m in b['maps'])), 'main', [m['title'] for m in b['maps'] if m['main']], [(hex(s['a']), hex(s['b'])) for s in b['sums']])
