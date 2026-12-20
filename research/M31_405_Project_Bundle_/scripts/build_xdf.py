import os
import xml.etree.ElementTree as ET
from xml.dom import minidom

BIN_PATH = "downloads/motronic_405.bin"
OUT_PATH = "artifacts/file_generation/ttl=63d/output/motronic_m31_405_ru.xdf"

with open(BIN_PATH, "rb") as f:
    data = f.read()

def decode_axis(rom_off, n):
    raw = list(data[rom_off : rom_off + n])
    pts = [256 - raw[-1]]
    for d in reversed(raw[:-1]):
        pts.append(pts[-1] - d)
    pts.reverse()
    return pts

def add_cat(parent, cat_id, name):
    return ET.SubElement(parent, "XDFCATEGORY", {"index": f"0x{cat_id:X}", "name": name})

def add_constant(parent, title, desc, addr, size_bits=8, signed=False, lsb_first=True,
                 units="", eq="X", decimals=0, cat_id=None, min_val=None, max_val=None):
    flags = 0x00
    if signed:
        flags |= 0x01
    if lsb_first and size_bits > 8:
        flags |= 0x02
    const = ET.SubElement(parent, "XDFCONSTANT", {"uniqueid": f"0x{addr:X}", "flags": "0x1"})
    ET.SubElement(const, "title").text = title
    ET.SubElement(const, "description").text = desc
    if cat_id is not None:
        ET.SubElement(const, "CATEGORYMEM", {"index": "0", "category": str(cat_id)})
    ET.SubElement(const, "EMBEDDEDDATA", {
        "mmedtypeflags": f"0x{flags:02X}",
        "mmedaddress": f"0x{addr:X}",
        "mmedelementsizebits": str(size_bits),
        "mmedmajorstridebits": "0",
        "mmedminorstridebits": "0"
    })
    ET.SubElement(const, "units").text = units
    ET.SubElement(const, "decimalpl").text = str(decimals)
    ET.SubElement(const, "datatype").text = "0"
    ET.SubElement(const, "unittype").text = "0"
    ET.SubElement(const, "DALINK", {"index": "0"})
    math = ET.SubElement(const, "MATH", {"equation": eq})
    ET.SubElement(math, "VAR", {"id": "X"})
    if min_val is not None:
        ET.SubElement(const, "rangehigh").text = str(max_val)
        ET.SubElement(const, "rangelow").text = str(min_val)
    return const

def add_table(parent, title, desc, data_addr, cols, rows,
              x_labels, x_units, y_labels, y_units,
              z_units, z_eq, z_decimals=2, size_bits=8, col_major=True,
              lsb_first=True, cat_id=None):
    tbl = ET.SubElement(parent, "XDFTABLE", {"uniqueid": f"0x{data_addr:X}", "flags": "0x30"})
    ET.SubElement(tbl, "title").text = title
    ET.SubElement(tbl, "description").text = desc
    if cat_id is not None:
        ET.SubElement(tbl, "CATEGORYMEM", {"index": "0", "category": str(cat_id)})

    ax_x = ET.SubElement(tbl, "XDFAXIS", {"id": "x", "uniqueid": "0x0"})
    ET.SubElement(ax_x, "EMBEDDEDDATA", {"mmedelementsizebits": "8", "mmedmajorstridebits": "-8", "mmedminorstridebits": "0"})
    ET.SubElement(ax_x, "units").text = x_units
    ET.SubElement(ax_x, "indexcount").text = str(cols)
    ET.SubElement(ax_x, "decimalpl").text = "2" if any("." in str(v) for v in x_labels) else "0"
    ET.SubElement(ax_x, "embedinfo", {"type": "1"})
    ET.SubElement(ax_x, "datatype").text = "0"
    ET.SubElement(ax_x, "unittype").text = "0"
    ET.SubElement(ax_x, "DALINK", {"index": "0"})
    for i, lbl in enumerate(x_labels):
        ET.SubElement(ax_x, "LABEL", {"index": str(i), "value": str(lbl)})
    mx = ET.SubElement(ax_x, "MATH", {"equation": "X"})
    ET.SubElement(mx, "VAR", {"id": "X"})

    ax_y = ET.SubElement(tbl, "XDFAXIS", {"id": "y", "uniqueid": "0x0"})
    ET.SubElement(ax_y, "EMBEDDEDDATA", {"mmedelementsizebits": "8", "mmedmajorstridebits": "-8", "mmedminorstridebits": "0"})
    ET.SubElement(ax_y, "units").text = y_units
    ET.SubElement(ax_y, "indexcount").text = str(rows)
    ET.SubElement(ax_y, "decimalpl").text = "2" if any("." in str(v) for v in y_labels) else "0"
    ET.SubElement(ax_y, "embedinfo", {"type": "1"})
    ET.SubElement(ax_y, "datatype").text = "0"
    ET.SubElement(ax_y, "unittype").text = "0"
    ET.SubElement(ax_y, "DALINK", {"index": "0"})
    for i, lbl in enumerate(y_labels):
        ET.SubElement(ax_y, "LABEL", {"index": str(i), "value": str(lbl)})
    my = ET.SubElement(ax_y, "MATH", {"equation": "X"})
    ET.SubElement(my, "VAR", {"id": "X"})

    ax_z = ET.SubElement(tbl, "XDFAXIS", {"id": "z"})
    z_flags = 0x02 if (lsb_first and size_bits > 8) else 0x00
    if col_major and rows > 1:
        major_stride = size_bits
        minor_stride = rows * size_bits
    else:
        major_stride = cols * size_bits if rows > 1 else size_bits
        minor_stride = size_bits
    ET.SubElement(ax_z, "EMBEDDEDDATA", {
        "mmedtypeflags": f"0x{z_flags:02X}",
        "mmedaddress": f"0x{data_addr:X}",
        "mmedelementsizebits": str(size_bits),
        "mmedrowcount": str(rows),
        "mmedcolcount": str(cols),
        "mmedmajorstridebits": str(major_stride),
        "mmedminorstridebits": str(minor_stride)
    })
    ET.SubElement(ax_z, "units").text = z_units
    ET.SubElement(ax_z, "decimalpl").text = str(z_decimals)
    ET.SubElement(ax_z, "outputtype").text = "1"
    ET.SubElement(ax_z, "datatype").text = "0"
    ET.SubElement(ax_z, "unittype").text = "0"
    ET.SubElement(ax_z, "DALINK", {"index": "0"})
    mz = ET.SubElement(ax_z, "MATH", {"equation": z_eq})
    ET.SubElement(mz, "VAR", {"id": "X"})
    return tbl

root = ET.Element("XDFFORMAT", {"version": "1.70"})
hdr = ET.SubElement(root, "XDFHEADER")
ET.SubElement(hdr, "flags").text = "0x1"
ET.SubElement(hdr, "deftitle").text = "BMW M50B25 Non-VANOS — Bosch Motronic M3.1 (0 261 200 405) [RU v2]"
ET.SubElement(hdr, "description").text = (
    "Полное определение (XDF v2) для прошивки Bosch Motronic M3.1 (0261200405, SW 1267356548, 32 КБ 27C256 / 1-я половина 27C512).\n"
    "Все адреса, оси (°C, RPM, В) и формулы проверены по дизассемблеру 80C196KB.\n"
    "Внимание: в 405 нет датчиков детонации (M50 без VANOS). При изменении калибровок пересчитывайте/компенсируйте контрольную сумму 0x7FFC-0x7FFD."
)
ET.SubElement(hdr, "author").text = "Motronic M3.1 405 RE"
ET.SubElement(hdr, "baseoffset", {"offset": "0", "subtract": "0"})
ET.SubElement(hdr, "DEFAULTS", {
    "datasizeinbits": "8",
    "sigdigits": "2",
    "outputtype": "1",
    "signed": "0",
    "lsbfirst": "1",
    "float": "0"
})
ET.SubElement(hdr, "REGION", {
    "type": "0xFFFFFFFF",
    "startaddress": "0x0",
    "size": "0x8000",
    "regionflags": "0x0",
    "name": "Binary File (32KB EPROM)",
    "desc": "Основной образ EPROM 0x0000-0x7FFF (CPU 0x8000-0xFFFF)"
})

cats = [
    (1, "1. Зажигание (УОЗ)"),
    (2, "2. Топливо (Смесь / VE)"),
    (3, "3. ДМРВ (MAF), Alpha-N и ошибка 1215"),
    (4, "4. Отсечка, Fuel Cut и Fuel Restore"),
    (5, "5. Форсунки, катушки (Dwell) и ускорение"),
    (6, "6. Пуск, прогрев (ДТОЖ), ХХ и исполнительные"),
    (7, "7. Контрольная сумма и идентификация"),
]
for cid, cname in cats:
    add_cat(hdr, cid, cname)

# 1. Ignition
rpm58 = [p * 40 for p in decode_axis(0x7427, 16)]
load58 = decode_axis(0x7439, 12)
add_table(root, "УОЗ — Основная карта (Part-Throttle / Overrun) 16x12",
          "Карта idx 58 (0x7425). Работает на частичных нагрузках и на накате выше 3000 об/мин (reg_B6.0=0, reg_B6.1=0).\n"
          "Нижние строки нагрузки (Load 20-30) выше 3000 об/мин используются на сбросе газа (зона попкорна при отключенном Fuel Cut).\n"
          "Формула: X * 0.75 - 22.5 (0x1E = 0 град ВМТ, <30 = после ВМТ / откат).",
          0x7445, 16, 12, rpm58, "RPM", load58, "Load (reg_D2)", "° ВМТ", "X*0.75-22.5", 2, col_major=True, cat_id=1)

rpm57 = [p * 40 for p in decode_axis(0x73AD, 16)]
load57 = decode_axis(0x73BF, 6)
add_table(root, "УОЗ — Полная нагрузка (WOT) 16x6",
          "Карта idx 57 (0x73AB). Активна при reg_B6.0 = 1 (полный газ).\nФормула: X * 0.75 - 22.5.",
          0x73C5, 16, 6, rpm57, "RPM", load57, "Load (reg_D2)", "° ВМТ", "X*0.75-22.5", 2, col_major=True, cat_id=1)

rpm55 = [p * 40 for p in decode_axis(0x7391, 8)]
add_table(root, "УОЗ — Холостой ход (Idle Ignition) 8x1",
          "Карта idx 55 (0x738F). Активна при reg_B6.1 = 1 (закрытый дроссель до 3000 об/мин, порог 0x6BDA=0x4B).\n"
          "ВАЖНО: точки 520-1600 об/мин не трогать! Для попкорна ниже 3000 об/мин откатывать только 2000-3000 об/мин.",
          0x7399, 8, 1, rpm55, "RPM", ["Idle"], "-", "° ВМТ", "X*0.75-22.5", 2, col_major=False, cat_id=1)

rpm47 = [p * 40 for p in decode_axis(0x7313, 3)]
add_table(root, "УОЗ — Пуск двигателя (Cranking) 3x1",
          "Карта idx 47 (0x7311). Активна при прокрутке стартером (reg_B6.2 = 1).",
          0x7316, 3, 1, rpm47, "RPM", ["Start"], "-", "° ВМТ", "X*0.75-22.5", 2, col_major=False, cat_id=1)

# 2. Fuel (now in X/128 coefficient!)
rpm27 = [p * 40 for p in decode_axis(0x70FE, 16)]
load27 = decode_axis(0x7110, 12)
add_table(root, "Топливо — Основная карта (Part-Throttle VE) 16x12",
          "Карта idx 27 (0x70FC). Коррекционный множитель подачи топлива (X / 128; 1.00 = без коррекции).",
          0x711C, 16, 12, rpm27, "RPM", load27, "Load (reg_D2)", "коэфф.", "X/128", 3, col_major=True, cat_id=2)

rpm26 = [p * 40 for p in decode_axis(0x70DC, 16)]
add_table(root, "Топливо — Полная нагрузка (WOT Enrichment) 16x1",
          "Карта idx 26 (0x70DA). Обогащение на полном газу (X / 128; 1.00 = база).",
          0x70EC, 16, 1, rpm26, "RPM", ["WOT"], "-", "коэфф.", "X/128", 3, col_major=False, cat_id=2)

# 3. MAF, Alpha-N & 1215
add_table(root, "ДМРВ — Таблица тарировки (MAF Transfer) 256x1 [16-bit]",
          "Таблица 0x6BFC-0x6DFB: 256 16-битных значений (LE) по 10-битному АЦП (индекс i = 0..255 -> V = i * 5 / 255).\n"
          "Внутренний код 0x5997 интерполирует расход воздуха reg_8C по этой таблице.",
          0x6BFC, 256, 1, [f"{i*5/255:.2f}V" for i in range(256)], "Вольт", ["Airflow"], "-", "raw", "X", 0,
          size_bits=16, col_major=False, lsb_first=True, cat_id=3)

rpm33 = [p * 40 for p in decode_axis(0x720C, 6)]
tps33 = decode_axis(0x7214, 7)
add_table(root, "Alpha-N — Аварийная карта расчёта (RPM x TPS) 6x7",
          "Карта idx 33 (0x720A, вызов 0x425F по #0x823A). Реальная 3D-карта расчёта TPS_factor (reg_49 -> [0x4663]) при отказе ДМРВ (1215) для формулы 0x44CC.",
          0x721B, 6, 7, rpm33, "RPM", tps33, "TPS (reg_CB)", "raw", "X", 0, col_major=True, cat_id=3)

add_constant(root, "ДМРВ — Константа форсунок (Injector Constant)",
             "0x6A16 (16-bit LE). Сток: 43478 (0xA9D6). Участвует в расчёте нагрузки tl = (reg_8C * K * 2) / RPM и в формуле Alpha-N (0x44CC).",
             0x6A16, size_bits=16, units="raw", eq="X", decimals=0, cat_id=3)

add_constant(root, "ДМРВ — Нижний порог ошибки 1215 (MAF MIN)",
             "0x6BB6 (16-bit LE). Сток: 20 (~0.04 В). Если значение из таблицы MAF ниже этого порога — мгновенная ошибка 1215 и переход в Alpha-N.\n"
             "Для плёночного ДМРВ с нулём ~0.9-1.0 В (таблица ~50) ставить 2..5.",
             0x6BB6, size_bits=16, units="raw", eq="X", decimals=0, cat_id=3)

add_constant(root, "ДМРВ — Верхний порог ошибки 1215 (MAF MAX)",
             "0x6BB4 (16-bit LE). Сток: 3000 (~4.69 В). Если значение из таблицы MAF выше этого порога — мгновенная ошибка 1215 и Alpha-N.\n"
             "Для Toyota MAF (при 4.0 В = 3001, макс = 3432) нужно 3550..3691.",
             0x6BB4, size_bits=16, units="raw", eq="X", decimals=0, cat_id=3)

add_constant(root, "ДМРВ — Множитель потолка по оборотам (MAF RPM Limit)",
             "0x6BB8 (16-bit LE). Сток: 11796. Порог = (RPM_0x4472 * K) >> 16. Защита от завышенного сигнала на низких оборотах.",
             0x6BB8, size_bits=16, units="raw", eq="X", decimals=0, cat_id=3)

add_constant(root, "ДМРВ — Счётчик циклов ошибки по RPM (Debounce)",
             "0x6BD4 (8-bit). Сток: 200 циклов (0xC8). Сколько циклов подряд сигнал должен превышать потолок RPM для записи ошибки 1215.",
             0x6BD4, size_bits=8, units="циклы", eq="X", decimals=0, cat_id=3)

add_constant(root, "ДМРВ — Счётчик проверки правдоподобности (Plausibility vs Alpha-N)",
             "0x6BBC (16-bit LE). Сток: 6000 циклов. Сравнение расхода MAF и расчётного Alpha-N (0.5x..2x).",
             0x6BBC, size_bits=16, units="циклы", eq="X", decimals=0, cat_id=3)

# 4. Rev Limit / Fuel Cut / Restore
add_constant(root, "Отсечка по оборотам (Rev Limit)",
             "0x6A18 (16-bit LE). Сток: 26000 (0x6590). Внутренний формат 0x4472: RPM = X / 4 (26000 = 6500 об/мин).\n"
             "В 0x5FA3 выставляет флаг reg_C5.6 при превышении.",
             0x6A18, size_bits=16, units="RPM", eq="X/4", decimals=0, cat_id=4)

add_table(root, "Fuel Cut / Overrun — Полный блок порогов (0x6ABF-0x6AC7) 9x1",
          "Блок 0x6ABF..0x6AC7 (9 байт). Пороги и таймеры отключения подачи топлива на сбросе газа (принудительный ХХ, 0x4660-0x4765).",
          0x6ABF, 9, 1, [f"0x{a:04X}" for a in range(0x6ABF, 0x6AC8)], "Адрес", ["FuelCut"], "-", "raw", "X", 0, col_major=False, cat_id=4)

add_table(root, "Fuel Restore — Полный блок возврата топлива (0x6BE8-0x6BEE) 7x1",
          "Блок 0x6BE8..0x6BEE (7 байт). Пороги и счётчики возобновления подачи топлива на накате (переменные 0x4532..0x4537).",
          0x6BE8, 7, 1, [f"0x{a:04X}" for a in range(0x6BE8, 0x6BEF)], "Адрес", ["FuelRestore"], "-", "raw", "X", 0, col_major=False, cat_id=4)

# 5. Injectors, Dwell, Accel
vbat9 = [round(p * 0.068, 2) for p in decode_axis(0x6F6C, 5)]
add_table(root, "Форсунки — Лаг по напряжению (Dead Time / Voltage Comp) 5x1",
          "Карта idx 9 (0x6F6A). Компенсация времени открытия форсунки от напряжения бортсети (reg_D5, 0.068 В/LSB).",
          0x6F71, 5, 1, vbat9, "Вольт", ["DeadTime"], "-", "raw", "X", 0, col_major=False, cat_id=5)

rpm62 = [p * 40 for p in decode_axis(0x7591, 12)]
vbat62 = [round(p * 0.068, 2) for p in decode_axis(0x759F, 7)]
add_table(root, "Катушки — Время накопления (Dwell) 12x7",
          "Карта idx 62 (0x758F). Время заряда катушек зажигания по оборотам и напряжению бортсети (reg_D5).",
          0x75A6, 12, 7, rpm62, "RPM", vbat62, "Вольт", "raw", "X", 0, col_major=True, cat_id=5)

for i, (addr, title) in enumerate([
    (0x7696, "Ускорительный насос 1 (Accel Enrichment) 4x6"),
    (0x76BC, "Ускорительный насос 2 (Accel Enrichment) 4x6"),
    (0x76E2, "Ускорительный насос 3 (Accel Enrichment) 4x6"),
]):
    rx = [p * 40 for p in decode_axis(addr + 2, 4)]
    ly = decode_axis(addr + 8, 6)
    add_table(root, title,
              f"Карта idx {69+i} (0x{addr:04X}). Обогащение при резком открытии дросселя.",
              addr + 14, 4, 6, rx, "RPM", ly, "Load (reg_D2)", "raw", "X", 0, col_major=True, cat_id=5)

# 6. Warmup (ECT), Idle, Actuators
for addr, idx_num, title in [
    (0x700D, 15, "Прогрев / Послепусковое обогащение 1 (ECT) 6x1"),
    (0x7077, 19, "Прогрев / Послепусковое обогащение 2 (ECT) 6x1"),
    (0x7099, 22, "Прогрев / Послепусковое обогащение 3 (ECT) 6x1"),
    (0x7261, 35, "Пусковое топливо / обогащение 4 (ECT) 5x1"),
    (0x7289, 37, "Пусковое топливо / обогащение 5 (ECT) 4x1"),
    (0x7798, 79, "Температурная коррекция по ОЖ 6 (ECT) 4x1"),
]:
    n = data[addr + 1]
    t_pts = [round(p * 0.75 - 48, 1) for p in decode_axis(addr + 2, n)]
    add_table(root, title,
              f"Карта idx {idx_num} (0x{addr:04X}). Ось температуры ОЖ (reg_D4): T = raw * 0.75 - 48 °C.",
              addr + 2 + n, n, 1, t_pts, "°C", ["Корр."], "-", "raw", "X", 0, col_major=False, cat_id=6)

add_constant(root, "ХХ — Порог выхода по оборотам (Idle RPM Threshold)",
             "0x6BDA (8-bit). Сток: 0x4B (75 * 40 = 3000 об/мин). Выше этого порога флаг ХХ (reg_B6.1) сбрасывается даже при закрытом дросселе.",
             0x6BDA, size_bits=8, units="RPM", eq="X*40", decimals=0, cat_id=6)

add_constant(root, "WOT — Порог нагрузки/ДПДЗ для перехода в полный газ",
             "0x6BDB (8-bit). Сток: 0x78 (120). Порог reg_D2 в 0x40A2/0x40C5 для включения флага полной нагрузки (reg_B6.0 = 1).",
             0x6BDB, size_bits=8, units="raw", eq="X", decimals=0, cat_id=6)

add_constant(root, "РХХ (1262) — Калибровка обмотки 1 (IACV Coil 1)",
             "0x6B38 (16-bit LE). Базовая калибровка ШИМ клапана холостого хода (обрабатывается в 0x29F0-0x2AA0).",
             0x6B38, size_bits=16, units="raw", eq="X", decimals=0, cat_id=6)

add_constant(root, "РХХ (1262) — Калибровка обмотки 2 (IACV Coil 2)",
             "0x6B3A (16-bit LE). Вторая обмотка 3-проводного РХХ Bosch.",
             0x6B3A, size_bits=16, units="raw", eq="X", decimals=0, cat_id=6)

add_constant(root, "Лямбда — Порог/калибровка подогрева (1264)",
             "0x6AC9 (8-bit). Диагностика и управление подогревом датчика кислорода (код 1264, 0x13D0-0x1420).",
             0x6AC9, size_bits=8, units="raw", eq="X", decimals=0, cat_id=6)

add_constant(root, "Лямбда — Порог ошибки 1221 (Lambda Control Limit 1)",
             "0x6B14 (16-bit LE). Диагностический порог лямбда-регулирования (код 1221).",
             0x6B14, size_bits=16, units="raw", eq="X", decimals=0, cat_id=6)

add_constant(root, "Лямбда — Порог ошибки 1222 (Lambda Control Limit 2)",
             "0x6B16 (16-bit LE). Диагностический порог лямбда-регулирования (код 1222).",
             0x6B16, size_bits=16, units="raw", eq="X", decimals=0, cat_id=6)

add_constant(root, "Адсорбер EVAP (1263) — Калибровка клапана",
             "0x6B2C (8-bit). Управление клапаном продувки адсорбера (DIS 36, код ошибки 1263).",
             0x6B2C, size_bits=8, units="raw", eq="X", decimals=0, cat_id=6)

# Extra Ignition Correction map (idx 54, 0x735B)
rpm54 = [p * 40 for p in decode_axis(0x735D, 6)]
load54 = decode_axis(0x7365, 6)
add_table(root, "Зажигание — Поправка УОЗ (Ignition Corr) 6x6",
          "Карта idx 54 (0x735B), вызывается в 0x2257 в конце расчёта УОЗ (RPM reg_CD × Load reg_D2).",
          0x736B, 6, 6, rpm54, "RPM", load54, "Load (reg_D2)", "raw", "X", 0, col_major=True, cat_id=2)

# 7. Checksum & Diagnostics
add_constant(root, "КС внутреннего ПЗУ CPU (Mask ROM Checksum)",
             "0x7FFA (16-bit LE). Сток: 0x5089 (89 50) — сумма байтов 0x2080..0x3FFF mask ROM 80C196KB. Не менять!",
             0x7FFA, size_bits=16, units="hex", eq="X", decimals=0, cat_id=7)

add_constant(root, "КС кода внешней ПЗУ (Code Checksum 0x8000-0xE9FF)",
             "0x7FFC (16-bit LE). Сток: 0x0EDC (DC 0E) — сумма байтов кода 0x0000..0x69FF (CPU 0x8000..0xE9FF). В стоке калибровки 0x6A00+ сюда не входят!",
             0x7FFC, size_bits=16, units="hex", eq="X", decimals=0, cat_id=7)

add_constant(root, "Граница калибровочной КС (Cal Checksum End)",
             "0x7FEE (16-bit BE). Сток: 0xEA00 (EA 00) — отключает проверку 3-й КС калибровок (0xEA00..0xFDEC) в стоковой 405.",
             0x7FEE, size_bits=16, units="hex", eq="X", decimals=0, cat_id=7)

add_constant(root, "Диагностика KW71 — Макс. обороты 5-baud инициализации",
             "0x0090 (CPU 0x8090, 8-bit). Сток: 0x32 (50 × 40 = 2000 об/мин). Выше этих оборотов 5-baud вход в диагностику блокируется.",
             0x0090, size_bits=8, units="RPM", eq="X*40", decimals=0, cat_id=7)

xml_bytes = minidom.parseString(ET.tostring(root, encoding="utf-8")).toprettyxml(indent="  ", encoding="utf-8")
os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
with open(OUT_PATH, "wb") as f:
    f.write(xml_bytes)

ET.parse(OUT_PATH)
print(f"OK: wrote {OUT_PATH} ({os.path.getsize(OUT_PATH)} bytes)")
