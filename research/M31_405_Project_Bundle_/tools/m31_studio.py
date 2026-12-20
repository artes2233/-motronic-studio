#!/usr/bin/env python3
"""
M31 Studio — Редактор карт (.bin 32К/64К) + K-line Онлайн-логгер и трассировщик
для BMW M50B25 Non-VANOS Bosch Motronic M3.1 (0 261 200 405, SW 1 267 356 548).

Запуск на Windows:
  py m31_studio.py [путь_к_прошивке.bin] [COM12]

Зависимости:
  - Python 3.8+ (tkinter входит в стандартную поставку Windows Python)
  - pyserial (только для подключения по K-line: py -m pip install pyserial)
"""

import csv
import os
import queue
import struct
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

try:
    import serial
    import serial.tools.list_ports
    HAS_SERIAL = True
except ImportError:
    HAS_SERIAL = False


BAUD_RATE = 10416
DEFAULT_PORT = "COM12"
FRAME_LEN = 20

#Цветовая палитра (тёмная тема)
BG_DARK = "#16191f"
BG_PANEL = "#1e222a"
BG_CARD = "#262b36"
FG_TEXT = "#e6eaf0"
FG_DIM = "#8f98a8"
ACCENT = "#3b82f6"
ACCENT_LIVE = "#06b6d4"
WARN = "#f59e0b"
OK_COLOR = "#10b981"
ERR_COLOR = "#ef4444"


def decode_axis(data: bytes, rom_off: int, n: int):
    raw = list(data[rom_off : rom_off + n])
    if not raw:
        return []
    pts = [256 - raw[-1]]
    for d in reversed(raw[:-1]):
        pts.append(pts[-1] - d)
    pts.reverse()
    return pts


def decode_ect(raw_byte: int) -> float:
    return round(raw_byte * 0.75 - 48.0, 1)


def calc_code_checksum(rom32: bytearray) -> int:
    return sum(rom32[0x0000:0x6A00]) & 0xFFFF


def interp_color(t: float) -> str:
    """t in [0.0, 1.0] -> hex RGB color (blue/green -> yellow -> red)."""
    t = max(0.0, min(1.0, t))
    if t < 0.5:
        k = t * 2.0
        r = int(34 + (234 - 34) * k)
        g = int(139 + (179 - 139) * k)
        b = int(94 + (48 - 94) * k)
    else:
        k = (t - 0.5) * 2.0
        r = int(234 + (220 - 234) * k)
        g = int(179 + (58 - 179) * k)
        b = int(48 + (58 - 48) * k)
    return f"#{r:02x}{g:02x}{b:02x}"


# Описание карт (совпадает с motronic_m31_405_ru.xdf)
MAP_SPECS = [
    # --- Онлайн-карты в свободной ОЗУ ЭБУ ---
    {
        "id": "live_fuel_8x8",
        "cat": "0. ОНЛАЙН ОЗУ (Live K-line)",
        "name": "[ОЗУ] Топливо 8×8 (0x4148, онлайн)",
        "addr": 0x4148, "cols": 8, "rows": 8, "bits": 8, "col_major": False, "is_ram": True,
        "x_axis": ("fixed", ["800", "1400", "2000", "2800", "3600", "4400", "5400", "6400"]),
        "y_axis": ("fixed", ["20", "40", "60", "80", "100", "120", "150", "180"]),
        "units": "коэфф.", "dec": 3,
        "to_phys": lambda x: x / 128.0,
        "to_raw": lambda v: int(round(v * 128.0)),
        "step_phys": 1.0 / 128.0,
        "trace": "rpm_load",
        "desc": "Живая 2D-карта топлива в свободной ОЗУ ЭБУ (0x4148..0x4187). Правки сразу уходят по K-line на работающем двигателе!",
    },
    {
        "id": "live_ign_6x6",
        "cat": "0. ОНЛАЙН ОЗУ (Live K-line)",
        "name": "[ОЗУ] Поправка УОЗ 6×6 (0x4369, онлайн)",
        "addr": 0x4369, "cols": 6, "rows": 6, "bits": 8, "col_major": False, "is_ram": True,
        "x_axis": ("fixed", ["800", "1600", "2600", "3800", "5000", "6200"]),
        "y_axis": ("fixed", ["20", "50", "80", "110", "140", "180"]),
        "units": "°", "dec": 2,
        "to_phys": lambda x: (x - 128) * 0.75,
        "to_raw": lambda v: int(round(v / 0.75 + 128)),
        "step_phys": 0.75,
        "trace": "rpm_load",
        "desc": "Живая 2D-карта коррекции УОЗ в свободной ОЗУ ЭБУ (0x4369..0x438C). Правки сразу уходят по K-line!",
    },
    # --- Зажигание ---
    {
        "id": "ign_pt",
        "cat": "1. Зажигание (УОЗ)",
        "name": "УОЗ — Основная (Part-Throttle) 16×12",
        "addr": 0x7445, "cols": 16, "rows": 12, "bits": 8, "col_major": True,
        "x_axis": ("rpm", 0x7427, 16), "y_axis": ("load", 0x7439, 12),
        "units": "° ВМТ", "dec": 1,
        "to_phys": lambda x: x * 0.75 - 22.5,
        "to_raw": lambda v: int(round((v + 22.5) / 0.75)),
        "step_phys": 0.75,
        "trace": "rpm_load",
        "desc": "Основная карта УОЗ (idx 58, 0x7425). Формула: X * 0.75 - 22.5°.",
    },
    {
        "id": "ign_wot",
        "cat": "1. Зажигание (УОЗ)",
        "name": "УОЗ — Полная нагрузка (WOT) 16×6",
        "addr": 0x73C5, "cols": 16, "rows": 6, "bits": 8, "col_major": True,
        "x_axis": ("rpm", 0x73AD, 16), "y_axis": ("load", 0x73BF, 6),
        "units": "° ВМТ", "dec": 1,
        "to_phys": lambda x: x * 0.75 - 22.5,
        "to_raw": lambda v: int(round((v + 22.5) / 0.75)),
        "step_phys": 0.75,
        "trace": "rpm_load",
        "desc": "Карта УОЗ при полном газе (reg_B6.0 = 1, idx 57).",
    },
    {
        "id": "ign_idle",
        "cat": "1. Зажигание (УОЗ)",
        "name": "УОЗ — Холостой ход (Idle) 8×1",
        "addr": 0x7399, "cols": 8, "rows": 1, "bits": 8, "col_major": False,
        "x_axis": ("rpm", 0x7391, 8), "y_axis": ("fixed", ["ХХ"]),
        "units": "° ВМТ", "dec": 1,
        "to_phys": lambda x: x * 0.75 - 22.5,
        "to_raw": lambda v: int(round((v + 22.5) / 0.75)),
        "step_phys": 0.75,
        "trace": "rpm_only",
        "desc": "УОЗ на закрытом дросселе (idx 55).",
    },
    {
        "id": "ign_crank",
        "cat": "1. Зажигание (УОЗ)",
        "name": "УОЗ — Пуск (Cranking) 3×1",
        "addr": 0x7316, "cols": 3, "rows": 1, "bits": 8, "col_major": False,
        "x_axis": ("rpm", 0x7313, 3), "y_axis": ("fixed", ["Пуск"]),
        "units": "° ВМТ", "dec": 1,
        "to_phys": lambda x: x * 0.75 - 22.5,
        "to_raw": lambda v: int(round((v + 22.5) / 0.75)),
        "step_phys": 0.75,
        "trace": "rpm_only",
        "desc": "УОЗ при прокрутке стартером (idx 47).",
    },
    {
        "id": "ign_corr",
        "cat": "1. Зажигание (УОЗ)",
        "name": "УОЗ — Поправка (Ign Corr) 6×6",
        "addr": 0x736B, "cols": 6, "rows": 6, "bits": 8, "col_major": True,
        "x_axis": ("rpm", 0x735D, 6), "y_axis": ("load", 0x7365, 6),
        "units": "raw", "dec": 0,
        "to_phys": lambda x: float(x),
        "to_raw": lambda v: int(round(v)),
        "step_phys": 1.0,
        "trace": "rpm_load",
        "desc": "Дополнительная поправка УОЗ в конце расчёта (idx 54, 0x735B).",
    },
    # --- Топливо ---
    {
        "id": "fuel_pt",
        "cat": "2. Топливо (Смесь / VE)",
        "name": "Топливо — Основная (Part-Throttle VE) 16×12",
        "addr": 0x711C, "cols": 16, "rows": 12, "bits": 8, "col_major": True,
        "x_axis": ("rpm", 0x70FE, 16), "y_axis": ("load", 0x7110, 12),
        "units": "коэфф.", "dec": 3,
        "to_phys": lambda x: x / 128.0,
        "to_raw": lambda v: int(round(v * 128.0)),
        "step_phys": 1.0 / 128.0,
        "trace": "rpm_load",
        "desc": "Основной коррекционный множитель топлива (idx 27). 1.000 = 128 (без коррекции).",
    },
    {
        "id": "fuel_wot",
        "cat": "2. Топливо (Смесь / VE)",
        "name": "Топливо — Полная нагрузка (WOT) 16×1",
        "addr": 0x70EC, "cols": 16, "rows": 1, "bits": 8, "col_major": False,
        "x_axis": ("rpm", 0x70DC, 16), "y_axis": ("fixed", ["WOT"]),
        "units": "коэфф.", "dec": 3,
        "to_phys": lambda x: x / 128.0,
        "to_raw": lambda v: int(round(v * 128.0)),
        "step_phys": 1.0 / 128.0,
        "trace": "rpm_only",
        "desc": "Обогащение на полном газу (idx 26). 1.000 = 128.",
    },
    {
        "id": "alpha_n",
        "cat": "2. Топливо (Смесь / VE)",
        "name": "Alpha-N — Аварийная карта (RPM × TPS) 6×7",
        "addr": 0x721B, "cols": 6, "rows": 7, "bits": 8, "col_major": True,
        "x_axis": ("rpm", 0x720C, 6), "y_axis": ("tps", 0x7214, 7),
        "units": "raw", "dec": 0,
        "to_phys": lambda x: float(x),
        "to_raw": lambda v: int(round(v)),
        "step_phys": 1.0,
        "trace": None,
        "desc": "Расчёт расхода при аварии ДМРВ и проверка правдоподобности (idx 33).",
    },
    # --- ДМРВ (MAF) ---
    {
        "id": "maf_table",
        "cat": "3. ДМРВ (MAF)",
        "name": "ДМРВ — Тарировка 256 точек (16×16, кг/ч)",
        "addr": 0x6BFC, "cols": 16, "rows": 16, "bits": 16, "col_major": False,
        "x_axis": ("fixed", [f"+{i}" for i in range(16)]),
        "y_axis": ("fixed", [f"{(r*16)*5/255:.2f}V" for r in range(16)]),
        "units": "кг/ч", "dec": 1,
        "to_phys": lambda x: x / 8.0,
        "to_raw": lambda v: int(round(v * 8.0)),
        "step_phys": 1.0,
        "trace": "maf_grid",
        "desc": "256-точечная таблица расхода воздуха (0x6BFC–0x6DFB, 16-bit LE). Индекс = row*16 + col (~0..5.00 В), кг/ч ≈ raw / 8.",
    },
    # --- Форсунки и катушки ---
    {
        "id": "dead_time",
        "cat": "4. Форсунки и катушки",
        "name": "Форсунки — Лаг по напряжению (Dead Time) 5×1",
        "addr": 0x6F71, "cols": 5, "rows": 1, "bits": 8, "col_major": False,
        "x_axis": ("vbat", 0x6F6C, 5), "y_axis": ("fixed", ["Лаг"]),
        "units": "raw", "dec": 0,
        "to_phys": lambda x: float(x),
        "to_raw": lambda v: int(round(v)),
        "step_phys": 1.0,
        "trace": None,
        "desc": "Компенсация времени открытия форсунки от напряжения АКБ (idx 9).",
    },
    {
        "id": "dwell",
        "cat": "4. Форсунки и катушки",
        "name": "Катушки — Время накопления (Dwell) 12×7",
        "addr": 0x75A6, "cols": 12, "rows": 7, "bits": 8, "col_major": True,
        "x_axis": ("rpm", 0x7591, 12), "y_axis": ("vbat", 0x759F, 7),
        "units": "raw", "dec": 0,
        "to_phys": lambda x: float(x),
        "to_raw": lambda v: int(round(v)),
        "step_phys": 1.0,
        "trace": None,
        "desc": "Время заряда катушек зажигания (idx 62).",
    },
    # --- Ускорение и прогрев ---
    {
        "id": "accel_1",
        "cat": "5. Ускорение и прогрев (ДТОЖ)",
        "name": "Ускорительный насос 1 (4×6)",
        "addr": 0x7696 + 2 + 4 + 6, "cols": 4, "rows": 6, "bits": 8, "col_major": True,
        "x_axis": ("raw", 0x7698, 4), "y_axis": ("raw", 0x769C, 6),
        "units": "raw", "dec": 0,
        "to_phys": lambda x: float(x), "to_raw": lambda v: int(round(v)),
        "step_phys": 1.0, "trace": None, "desc": "Обогащение при резком открытии дросселя (1).",
    },
    {
        "id": "ect_1",
        "cat": "5. Ускорение и прогрев (ДТОЖ)",
        "name": "Прогрев / Послепусковое обогащение 1 (6×1)",
        "addr": 0x7015, "cols": 6, "rows": 1, "bits": 8, "col_major": False,
        "x_axis": ("ect", 0x700F, 6), "y_axis": ("fixed", ["ECT1"]),
        "units": "raw", "dec": 0,
        "to_phys": lambda x: float(x), "to_raw": lambda v: int(round(v)),
        "step_phys": 1.0, "trace": None, "desc": "Коррекция топлива по температуре ОЖ (idx 15).",
    },
    {
        "id": "ect_2",
        "cat": "5. Ускорение и прогрев (ДТОЖ)",
        "name": "Прогрев / Послепусковое обогащение 2 (6×1)",
        "addr": 0x707F, "cols": 6, "rows": 1, "bits": 8, "col_major": False,
        "x_axis": ("ect", 0x7079, 6), "y_axis": ("fixed", ["ECT2"]),
        "units": "raw", "dec": 0,
        "to_phys": lambda x: float(x), "to_raw": lambda v: int(round(v)),
        "step_phys": 1.0, "trace": None, "desc": "Коррекция топлива по температуре ОЖ (idx 19).",
    },
]

CONST_SPECS = [
    {"key": "rev_limit", "name": "Отсечка по оборотам (RPM)", "addr": 0x6A18, "bits": 16,
     "to_phys": lambda x: x / 4.0, "to_raw": lambda v: int(round(v * 4.0)), "fmt": "{:.0f}",
     "hint": "Сток: 6500 об/мин (raw 26000)"},
    {"key": "inj_const", "name": "Константа форсунок (Injector Const)", "addr": 0x6A16, "bits": 16,
     "to_phys": lambda x: float(x), "to_raw": lambda v: int(round(v)), "fmt": "{:.0f}",
     "hint": "Сток: 43478 (152 cc/min). Новая = 43478 * 152 / cc_min"},
    {"key": "idle_rpm_thr", "name": "Порог выхода из ХХ (RPM)", "addr": 0x6BDA, "bits": 8,
     "to_phys": lambda x: x * 40.0, "to_raw": lambda v: int(round(v / 40.0)), "fmt": "{:.0f}",
     "hint": "Сток: 3000 об/мин (0x4B * 40)"},
    {"key": "wot_thr", "name": "Порог перехода в WOT (Load/TPS)", "addr": 0x6BDB, "bits": 8,
     "to_phys": lambda x: float(x), "to_raw": lambda v: int(round(v)), "fmt": "{:.0f}",
     "hint": "Сток: 120 (0x78)"},
    {"key": "maf_min", "name": "ДМРВ Мин. порог ошибки 1215 (raw)", "addr": 0x6BB6, "bits": 16,
     "to_phys": lambda x: float(x), "to_raw": lambda v: int(round(v)), "fmt": "{:.0f}",
     "hint": "Сток: 51 (~0.25 В)"},
    {"key": "maf_max", "name": "ДМРВ Макс. порог ошибки 1215 (raw)", "addr": 0x6BB4, "bits": 16,
     "to_phys": lambda x: float(x), "to_raw": lambda v: int(round(v)), "fmt": "{:.0f}",
     "hint": "Сток: 972 (~4.75 В)"},
    {"key": "maf_rpm_lim", "name": "ДМРВ Потолок по RPM (множитель)", "addr": 0x6BB8, "bits": 16,
     "to_phys": lambda x: float(x), "to_raw": lambda v: int(round(v)), "fmt": "{:.0f}",
     "hint": "Сток: 11796"},
]


class M31Studio(tk.Tk):
    def __init__(self, init_bin=None, init_port=DEFAULT_PORT):
        super().__init__()
        self.title("Motronic M3.1 Studio — Редактор карт и K-line Логгер (405)")
        self.geometry("1420x840")
        self.configure(bg=BG_DARK)

        self.rom32 = bytearray(0x8000)
        self.live_fuel_ram = bytearray([0x80] * 64)
        self.live_ign_ram = bytearray([0x80] * 36)
        self.has_rom = False
        self.rom_path = None
        self.is_64k = True
        self.dirty = False
        self.undo_stack = []

        self.current_spec = None
        self.selected_cells = set()  # {(r, c)}
        self.anchor_cell = None
        self.cell_widgets = {}  # (r, c) -> tk.Label
        self.const_vars = {}

        # Live K-line state
        self.ser = None
        self.rx_thread = None
        self.rx_stop = threading.Event()
        self.rx_queue = queue.Queue()
        self.csv_file = None
        self.csv_writer = None
        self.last_telem = None
        self.fuel_target = 0x80
        self.ign_target = 0x80
        self.last_traced_cell = None

        self._build_styles()
        self._build_ui(init_port)

        self.bind_all("<Control-z>", lambda e: self.undo())
        self.bind_all("<Control-s>", lambda e: self.save_bin())

        if init_bin and os.path.isfile(init_bin):
            self.load_bin_file(init_bin)
        else:
            # Попробовать найти рядом прошивку по умолчанию
            for cand in [
                "p405_w27c512_logger_online_64k.bin",
                "p405_logger_online_32k.bin",
                "motronic_405.bin",
            ]:
                if os.path.isfile(cand):
                    self.load_bin_file(cand)
                    break

        self.after(50, self._poll_rx_queue)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_styles(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background=BG_DARK)
        style.configure("Panel.TFrame", background=BG_PANEL)
        style.configure("Card.TFrame", background=BG_CARD)
        style.configure("TLabel", background=BG_DARK, foreground=FG_TEXT, font=("Segoe UI", 9))
        style.configure("Panel.TLabel", background=BG_PANEL, foreground=FG_TEXT, font=("Segoe UI", 9))
        style.configure("Card.TLabel", background=BG_CARD, foreground=FG_TEXT, font=("Segoe UI", 9))
        style.configure("Title.TLabel", background=BG_CARD, foreground=FG_TEXT, font=("Segoe UI", 10, "bold"))
        style.configure("Treeview", background=BG_PANEL, fieldbackground=BG_PANEL, foreground=FG_TEXT,
                        rowheight=24, font=("Segoe UI", 9))
        style.map("Treeview", background=[("selected", ACCENT)])

    def _build_ui(self, init_port):
        # Top toolbar
        top = tk.Frame(self, bg=BG_PANEL, height=44, padx=8, pady=6)
        top.pack(side=tk.TOP, fill=tk.X)

        def mk_btn(parent, text, cmd, bg=BG_CARD):
            return tk.Button(parent, text=text, command=cmd, bg=bg, fg=FG_TEXT,
                             activebackground=ACCENT, activeforeground="#ffffff",
                             relief=tk.FLAT, padx=10, pady=4, font=("Segoe UI", 9))

        mk_btn(top, "Открыть .bin", self.open_bin_dialog, ACCENT).pack(side=tk.LEFT, padx=3)
        mk_btn(top, "Сохранить (Ctrl+S)", self.save_bin).pack(side=tk.LEFT, padx=3)
        mk_btn(top, "Сохранить как 64К (W27C512)", lambda: self.save_bin_as(force_64k=True)).pack(side=tk.LEFT, padx=3)
        mk_btn(top, "Отменить (Ctrl+Z)", self.undo).pack(side=tk.LEFT, padx=3)

        self.lbl_file = tk.Label(top, text="Файл не загружен", bg=BG_PANEL, fg=FG_DIM, font=("Segoe UI", 9))
        self.lbl_file.pack(side=tk.LEFT, padx=14)

        self.lbl_cs = tk.Label(top, text="КС: —", bg=BG_PANEL, fg=FG_DIM, font=("Consolas", 9, "bold"))
        self.lbl_cs.pack(side=tk.RIGHT, padx=10)
        self.lbl_patch = tk.Label(top, text="", bg=BG_PANEL, fg=WARN, font=("Segoe UI", 9, "bold"))
        self.lbl_patch.pack(side=tk.RIGHT, padx=10)

        # Main 3-column layout
        main = tk.PanedWindow(self, orient=tk.HORIZONTAL, bg=BG_DARK, sashwidth=5, sashrelief=tk.FLAT)
        main.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

        # Left: Map Tree
        left = tk.Frame(main, bg=BG_PANEL, width=285)
        main.add(left, minsize=240)

        tk.Label(left, text="Карты и константы", bg=BG_PANEL, fg=FG_TEXT,
                 font=("Segoe UI", 10, "bold"), pady=6).pack(fill=tk.X)
        self.tree = ttk.Treeview(left, show="tree")
        self.tree.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)

        cat_nodes = {}
        for spec in MAP_SPECS:
            c = spec["cat"]
            if c not in cat_nodes:
                cat_nodes[c] = self.tree.insert("", tk.END, text=c, open=True)
            self.tree.insert(cat_nodes[c], tk.END, iid=spec["id"], text=spec["name"])
        self.tree.insert("", tk.END, iid="__constants__", text="6. Константы и калькулятор форсунок")

        # Center: Map Editor / Constants
        center = tk.Frame(main, bg=BG_DARK)
        main.add(center, minsize=620)

        # Map toolbar
        ed_bar = tk.Frame(center, bg=BG_PANEL, padx=6, pady=5)
        ed_bar.pack(side=tk.TOP, fill=tk.X)

        self.lbl_map_title = tk.Label(ed_bar, text="Выберите карту слева", bg=BG_PANEL, fg=FG_TEXT,
                                      font=("Segoe UI", 10, "bold"))
        self.lbl_map_title.pack(side=tk.LEFT, padx=4)

        mk_btn(ed_bar, "+1 шаг", lambda: self.adjust_selected_step(+1)).pack(side=tk.RIGHT, padx=2)
        mk_btn(ed_bar, "-1 шаг", lambda: self.adjust_selected_step(-1)).pack(side=tk.RIGHT, padx=2)
        mk_btn(ed_bar, "+5%", lambda: self.scale_selected(1.05)).pack(side=tk.RIGHT, padx=2)
        mk_btn(ed_bar, "-5%", lambda: self.scale_selected(0.95)).pack(side=tk.RIGHT, padx=2)
        mk_btn(ed_bar, "Задать...", self.set_selected_prompt).pack(side=tk.RIGHT, padx=2)
        mk_btn(ed_bar, "Интерполяция", self.interpolate_selected).pack(side=tk.RIGHT, padx=2)

        self.lbl_map_desc = tk.Label(center, text="", bg=BG_DARK, fg=FG_DIM,
                                     font=("Segoe UI", 8), anchor="w", justify=tk.LEFT)
        self.lbl_map_desc.pack(side=tk.TOP, fill=tk.X, padx=8, pady=(2, 4))

        # Scrollable canvas for table or constants
        self.canvas_frame = tk.Frame(center, bg=BG_DARK)
        self.canvas_frame.pack(fill=tk.BOTH, expand=True)

        self.ed_canvas = tk.Canvas(self.canvas_frame, bg=BG_DARK, highlightthickness=0)
        self.vbar = ttk.Scrollbar(self.canvas_frame, orient=tk.VERTICAL, command=self.ed_canvas.yview)
        self.hbar = ttk.Scrollbar(self.canvas_frame, orient=tk.HORIZONTAL, command=self.ed_canvas.xview)
        self.ed_canvas.configure(yscrollcommand=self.vbar.set, xscrollcommand=self.hbar.set)
        self.vbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.hbar.pack(side=tk.BOTTOM, fill=tk.X)
        self.ed_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.grid_inner = tk.Frame(self.ed_canvas, bg=BG_DARK)
        self.ed_canvas.create_window((0, 0), window=self.grid_inner, anchor="nw")
        self.grid_inner.bind("<Configure>",
                             lambda e: self.ed_canvas.configure(scrollregion=self.ed_canvas.bbox("all")))

        # Right: K-line Live Logger & Online Trim
        right = tk.Frame(main, bg=BG_PANEL, width=340)
        main.add(right, minsize=310)

        tk.Label(right, text="K-Line Логгер и Онлайн-трим", bg=BG_PANEL, fg=FG_TEXT,
                 font=("Segoe UI", 10, "bold"), pady=6).pack(fill=tk.X)

        conn_fr = tk.Frame(right, bg=BG_CARD, padx=8, pady=8)
        conn_fr.pack(fill=tk.X, padx=6, pady=4)

        tk.Label(conn_fr, text="Порт:", bg=BG_CARD, fg=FG_TEXT).grid(row=0, column=0, sticky="w")
        self.port_var = tk.StringVar(value=init_port)
        self.port_combo = ttk.Combobox(conn_fr, textvariable=self.port_var, width=10)
        self.port_combo.grid(row=0, column=1, padx=4)
        self._refresh_ports()
        mk_btn(conn_fr, "↻", self._refresh_ports).grid(row=0, column=2, padx=2)
        self.btn_conn = mk_btn(conn_fr, "Подключить", self.toggle_connect, OK_COLOR)
        self.btn_conn.grid(row=0, column=3, padx=4)

        self.var_csv = tk.BooleanVar(value=True)
        tk.Checkbutton(conn_fr, text="Записывать лог в CSV", variable=self.var_csv,
                       bg=BG_CARD, fg=FG_TEXT, selectcolor=BG_DARK,
                       activebackground=BG_CARD, activeforeground=FG_TEXT).grid(row=1, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self.lbl_conn_stat = tk.Label(conn_fr, text="Отключено", bg=BG_CARD, fg=FG_DIM, font=("Segoe UI", 8))
        self.lbl_conn_stat.grid(row=1, column=3, sticky="e", pady=(6, 0))

        # Telemetry grid
        tel_fr = tk.Frame(right, bg=BG_CARD, padx=8, pady=8)
        tel_fr.pack(fill=tk.X, padx=6, pady=4)
        self.tel_labels = {}
        fields = [
            ("rpm", "Обороты (RPM)"),
            ("maf", "ДМРВ (кг/ч)"),
            ("load", "Нагрузка (tl)"),
            ("ti", "Впрыск (мс)"),
            ("ign", "УОЗ (° ВМТ)"),
            ("clt", "ДТОЖ (°C)"),
            ("vbat", "Бортсеть (В)"),
            ("tps", "ДПДЗ (%)"),
            ("o2", "Лямбда (В)"),
            ("mode", "Режим / Отсечка"),
        ]
        for idx, (k, lbl) in enumerate(fields):
            tk.Label(tel_fr, text=lbl, bg=BG_CARD, fg=FG_DIM, font=("Segoe UI", 9)).grid(row=idx, column=0, sticky="w", pady=2)
            v = tk.Label(tel_fr, text="—", bg=BG_CARD, fg=FG_TEXT, font=("Consolas", 10, "bold"))
            v.grid(row=idx, column=1, sticky="e", pady=2)
            self.tel_labels[k] = v
        tel_fr.columnconfigure(1, weight=1)

        # Online RAM Trims
        trim_fr = tk.Frame(right, bg=BG_CARD, padx=8, pady=8)
        trim_fr.pack(fill=tk.X, padx=6, pady=4)
        tk.Label(trim_fr, text="Онлайн-подстройка в ОЗУ ЭБУ", bg=BG_CARD, fg=FG_TEXT,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w")

        # Fuel trim
        self.lbl_fuel_trim = tk.Label(trim_fr, text="Топливо (0x4304): 0.0% (0x80)", bg=BG_CARD, fg=OK_COLOR,
                                      font=("Consolas", 9, "bold"))
        self.lbl_fuel_trim.pack(anchor="w", pady=(6, 2))
        f_btns = tk.Frame(trim_fr, bg=BG_CARD)
        f_btns.pack(fill=tk.X)
        for txt, d in [("-5%", -6), ("-1%", -1), ("Сток", 0), ("+1%", +1), ("+5%", +6)]:
            cmd = (lambda delta=d: self.set_fuel_trim(0x80 if delta == 0 else self.fuel_target + delta))
            mk_btn(f_btns, txt, cmd, BG_PANEL).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)

        # Ign trim
        self.lbl_ign_trim = tk.Label(trim_fr, text="УОЗ (0x4306): +0.0° (0x80)", bg=BG_CARD, fg=ACCENT_LIVE,
                                     font=("Consolas", 9, "bold"))
        self.lbl_ign_trim.pack(anchor="w", pady=(8, 2))
        i_btns = tk.Frame(trim_fr, bg=BG_CARD)
        i_btns.pack(fill=tk.X)
        for txt, d in [("-3°", -4), ("-0.75°", -1), ("Сток", 0), ("+0.75°", +1), ("+3°", +4)]:
            cmd = (lambda delta=d: self.set_ign_trim(0x80 if delta == 0 else self.ign_target + delta))
            mk_btn(i_btns, txt, cmd, BG_PANEL).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)

        mk_btn(trim_fr, "Перенести трим в открытую карту", self.apply_live_trim_to_map, ACCENT).pack(
            fill=tk.X, pady=(10, 2))

        tk.Label(right,
                 text="Примечание: в стоковом ЭБУ M3.1 карты\n"
                      "лежат в ПЗУ (W27C512), поэтому онлайн\n"
                      "двигаются глобальные тримы 0x4304/0x4306,\n"
                      "а найденная поправка переносится в карту\n"
                      "и сохраняется в .bin с новой КС.",
                 bg=BG_PANEL, fg=FG_DIM, font=("Segoe UI", 8), justify=tk.LEFT).pack(
            side=tk.BOTTOM, fill=tk.X, padx=8, pady=8)

    def _refresh_ports(self):
        ports = [DEFAULT_PORT]
        if HAS_SERIAL:
            ports = [p.device for p in serial.tools.list_ports.comports()] or [DEFAULT_PORT]
        self.port_combo["values"] = ports

    # ---------------- File I/O ----------------
    def open_bin_dialog(self):
        path = filedialog.askopenfilename(
            title="Открыть прошивку Motronic M3.1 (32 КБ или 64 КБ)",
            filetypes=[("BIN files", "*.bin"), ("All files", "*.*")],
        )
        if path:
            self.load_bin_file(path)

    def load_bin_file(self, path: str):
        with open(path, "rb") as f:
            raw = f.read()
        if len(raw) == 65536:
            self.rom32 = bytearray(raw[:0x8000])
            self.is_64k = True
        elif len(raw) == 32768:
            self.rom32 = bytearray(raw)
            self.is_64k = False
        else:
            messagebox.showerror("Ошибка", f"Ожидается 32768 или 65536 байт, получено {len(raw)}.")
            return
        self.rom_path = path
        self.has_rom = True
        self.dirty = False
        self.undo_stack.clear()
        self._update_header_status()

        # Открыть основную карту УОЗ по умолчанию
        if self.current_spec is None:
            self.tree.selection_set("ign_pt")
            self._show_map(MAP_SPECS[0])
        else:
            self._refresh_current_view()

    def _update_header_status(self):
        if not self.has_rom:
            return
        name = os.path.basename(self.rom_path)
        size_str = "64К (W27C512)" if self.is_64k else "32К (27C256)"
        star = " *" if self.dirty else ""
        self.lbl_file.configure(text=f"{name} [{size_str}]{star}", fg=FG_TEXT)

        calc_cs = calc_code_checksum(self.rom32)
        stored_cs = struct.unpack_from("<H", self.rom32, 0x7FFC)[0]
        if calc_cs == stored_cs:
            self.lbl_cs.configure(text=f"КС 0x7FFC: 0x{stored_cs:04X} (OK)", fg=OK_COLOR)
        else:
            self.lbl_cs.configure(text=f"КС: 0x{stored_cs:04X} -> 0x{calc_cs:04X}", fg=WARN)

        if self.rom32[0x0CE4:0x0CEA] == bytes([0xFD, 0xFD, 0xFD, 0xEF, 0x1C, 0x6D]):
            self.lbl_patch.configure(text="Патч логгера: АКТИВЕН", fg=OK_COLOR)
        else:
            self.lbl_patch.configure(text="Патч логгера: СТОК (нет телеметрии)", fg=WARN)

    def save_bin(self):
        if not self.has_rom:
            return
        self._write_bin(self.rom_path, self.is_64k)

    def save_bin_as(self, force_64k=True):
        if not self.has_rom:
            return
        path = filedialog.asksaveasfilename(
            title="Сохранить прошивку",
            defaultextension=".bin",
            filetypes=[("BIN files", "*.bin")],
        )
        if path:
            self._write_bin(path, force_64k)
            self.rom_path = path
            self.is_64k = force_64k
            self._update_header_status()

    def _write_bin(self, path: str, as_64k: bool):
        cs = calc_code_checksum(self.rom32)
        struct.pack_into("<H", self.rom32, 0x7FFC, cs)
        out = bytes(self.rom32) * 2 if as_64k else bytes(self.rom32)
        with open(path, "wb") as f:
            f.write(out)
        self.dirty = False
        self._update_header_status()
        messagebox.showinfo("Сохранено", f"Файл сохранён:\n{path}\nКС кода 0x7FFC = 0x{cs:04X}")

    # ---------------- Undo & Cell Helpers ----------------
    def _push_undo(self):
        self.undo_stack.append(bytes(self.rom32))
        if len(self.undo_stack) > 30:
            self.undo_stack.pop(0)

    def undo(self):
        if not self.undo_stack:
            return
        self.rom32 = bytearray(self.undo_stack.pop())
        self.dirty = True
        self._update_header_status()
        self._refresh_current_view()

    def _cell_offset(self, spec, r: int, c: int) -> int:
        step = spec["bits"] // 8
        if spec["col_major"] and spec["rows"] > 1:
            return spec["addr"] + (c * spec["rows"] + r) * step
        return spec["addr"] + (r * spec["cols"] + c) * step

    def _read_cell_raw(self, spec, r: int, c: int) -> int:
        if spec.get("is_ram"):
            idx = r * spec["cols"] + c
            buf = self.live_fuel_ram if spec["id"] == "live_fuel_8x8" else self.live_ign_ram
            return buf[idx]
        off = self._cell_offset(spec, r, c)
        if spec["bits"] == 16:
            return struct.unpack_from("<H", self.rom32, off)[0]
        return self.rom32[off]

    def _write_cell_raw(self, spec, r: int, c: int, val: int):
        max_v = 65535 if spec["bits"] == 16 else 255
        val = max(0, min(max_v, int(val)))
        if spec.get("is_ram"):
            idx = r * spec["cols"] + c
            buf = self.live_fuel_ram if spec["id"] == "live_fuel_8x8" else self.live_ign_ram
            buf[idx] = val
            if self.ser is not None:
                addr = spec["addr"] + idx
                self.ser.write(bytes([0x57, addr & 0xFF, (addr >> 8) & 0xFF, val]))
            return
        off = self._cell_offset(spec, r, c)
        if spec["bits"] == 16:
            struct.pack_into("<H", self.rom32, off, val)
        else:
            self.rom32[off] = val

    # ---------------- View Rendering ----------------
    def _on_tree_select(self, _event):
        if not self.has_rom:
            return
        sel = self.tree.selection()
        if not sel:
            return
        iid = sel[0]
        if iid == "__constants__":
            self.current_spec = "__constants__"
            self._show_constants()
            return
        for spec in MAP_SPECS:
            if spec["id"] == iid:
                self._show_map(spec)
                return

    def _refresh_current_view(self):
        if self.current_spec == "__constants__":
            self._show_constants()
        elif isinstance(self.current_spec, dict):
            self._show_map(self.current_spec)

    def _clear_grid(self):
        for w in self.grid_inner.winfo_children():
            w.destroy()
        self.cell_widgets.clear()
        self.last_traced_cell = None

    def _resolve_axis(self, ax_def):
        kind = ax_def[0]
        if kind == "fixed":
            return ax_def[1]
        _, off, n = ax_def
        pts = decode_axis(self.rom32, off, n)
        if kind == "rpm":
            return [str(p * 40) for p in pts]
        if kind == "vbat":
            return [f"{p * 0.068:.1f}V" for p in pts]
        if kind == "ect":
            return [f"{decode_ect(p):.0f}°C" for p in pts]
        return [str(p) for p in pts]

    def _show_map(self, spec):
        self.current_spec = spec
        self.selected_cells.clear()
        self.anchor_cell = None
        self._clear_grid()

        self.lbl_map_title.configure(text=f"{spec['name']}  [{spec['units']}]")
        self.lbl_map_desc.configure(text=spec["desc"])

        x_labels = self._resolve_axis(spec["x_axis"])
        y_labels = self._resolve_axis(spec["y_axis"])
        rows, cols = spec["rows"], spec["cols"]

        # Compute min/max for heatmap
        vals = [spec["to_phys"](self._read_cell_raw(spec, r, c)) for r in range(rows) for c in range(cols)]
        vmin, vmax = min(vals), max(vals)
        span = (vmax - vmin) if vmax > vmin else 1.0

        # Corner label
        tk.Label(self.grid_inner, text="Y \\ X", bg=BG_PANEL, fg=FG_DIM,
                 width=8, relief=tk.RIDGE, bd=1, font=("Consolas", 9)).grid(row=0, column=0, sticky="nsew")

        for c, xl in enumerate(x_labels):
            tk.Label(self.grid_inner, text=xl, bg=BG_PANEL, fg=FG_TEXT,
                     width=7, relief=tk.RIDGE, bd=1, font=("Consolas", 9, "bold")).grid(row=0, column=c + 1, sticky="nsew")

        for r, yl in enumerate(y_labels):
            tk.Label(self.grid_inner, text=yl, bg=BG_PANEL, fg=FG_TEXT,
                     width=8, relief=tk.RIDGE, bd=1, font=("Consolas", 9, "bold")).grid(row=r + 1, column=0, sticky="nsew")
            for c in range(cols):
                raw_v = self._read_cell_raw(spec, r, c)
                phys_v = spec["to_phys"](raw_v)
                color = interp_color((phys_v - vmin) / span)
                fmt = f"{{:.{spec['dec']}f}}"
                lbl = tk.Label(
                    self.grid_inner, text=fmt.format(phys_v),
                    bg=color, fg="#111111", width=7, height=1,
                    relief=tk.FLAT, bd=2, font=("Consolas", 9, "bold"),
                )
                lbl.grid(row=r + 1, column=c + 1, padx=1, pady=1, sticky="nsew")
                lbl.bind("<Button-1>", lambda e, rr=r, cc=c: self._on_cell_click(e, rr, cc))
                lbl.bind("<Double-Button-1>", lambda e, rr=r, cc=c: self._on_cell_edit(rr, cc))
                self.cell_widgets[(r, c)] = lbl

    def _refresh_map_cells(self):
        spec = self.current_spec
        if not isinstance(spec, dict):
            return
        rows, cols = spec["rows"], spec["cols"]
        vals = [spec["to_phys"](self._read_cell_raw(spec, r, c)) for r in range(rows) for c in range(cols)]
        vmin, vmax = min(vals), max(vals)
        span = (vmax - vmin) if vmax > vmin else 1.0
        fmt = f"{{:.{spec['dec']}f}}"

        for (r, c), lbl in self.cell_widgets.items():
            phys_v = spec["to_phys"](self._read_cell_raw(spec, r, c))
            color = interp_color((phys_v - vmin) / span)
            is_sel = (r, c) in self.selected_cells
            lbl.configure(
                text=fmt.format(phys_v),
                bg="#ffffff" if is_sel else color,
                fg="#000000",
                relief=tk.SOLID if is_sel else tk.FLAT,
            )

    def _on_cell_click(self, event, r: int, c: int):
        shift = (event.state & 0x0001) != 0
        ctrl = (event.state & 0x0004) != 0
        if shift and self.anchor_cell is not None:
            r0, c0 = self.anchor_cell
            r_lo, r_hi = min(r0, r), max(r0, r)
            c_lo, c_hi = min(c0, c), max(c0, c)
            self.selected_cells = {(rr, cc) for rr in range(r_lo, r_hi + 1) for cc in range(c_lo, c_hi + 1)}
        elif ctrl:
            if (r, c) in self.selected_cells:
                self.selected_cells.remove((r, c))
            else:
                self.selected_cells.add((r, c))
            self.anchor_cell = (r, c)
        else:
            self.selected_cells = {(r, c)}
            self.anchor_cell = (r, c)
        self._refresh_map_cells()

    def _on_cell_edit(self, r: int, c: int):
        self.selected_cells = {(r, c)}
        self.anchor_cell = (r, c)
        self._refresh_map_cells()
        self.set_selected_prompt()

    def _target_cells(self):
        if self.selected_cells:
            return list(self.selected_cells)
        spec = self.current_spec
        if isinstance(spec, dict):
            return [(r, c) for r in range(spec["rows"]) for c in range(spec["cols"])]
        return []

    def adjust_selected_step(self, sign: int):
        spec = self.current_spec
        if not isinstance(spec, dict) or not self.has_rom:
            return
        self._push_undo()
        for r, c in self._target_cells():
            cur_raw = self._read_cell_raw(spec, r, c)
            new_phys = spec["to_phys"](cur_raw) + sign * spec["step_phys"]
            self._write_cell_raw(spec, r, c, spec["to_raw"](new_phys))
        self.dirty = True
        self._update_header_status()
        self._refresh_map_cells()

    def scale_selected(self, factor: float):
        spec = self.current_spec
        if not isinstance(spec, dict) or not self.has_rom:
            return
        self._push_undo()
        for r, c in self._target_cells():
            cur_raw = self._read_cell_raw(spec, r, c)
            new_phys = spec["to_phys"](cur_raw) * factor
            self._write_cell_raw(spec, r, c, spec["to_raw"](new_phys))
        self.dirty = True
        self._update_header_status()
        self._refresh_map_cells()

    def set_selected_prompt(self):
        spec = self.current_spec
        if not isinstance(spec, dict) or not self.has_rom:
            return
        cells = self._target_cells()
        cur = spec["to_phys"](self._read_cell_raw(spec, cells[0][0], cells[0][1]))
        val = simpledialog.askfloat("Задать значение", f"Новое значение ({spec['units']}):", initialvalue=round(cur, spec["dec"]))
        if val is None:
            return
        self._push_undo()
        raw_v = spec["to_raw"](val)
        for r, c in cells:
            self._write_cell_raw(spec, r, c, raw_v)
        self.dirty = True
        self._update_header_status()
        self._refresh_map_cells()

    def interpolate_selected(self):
        spec = self.current_spec
        if not isinstance(spec, dict) or len(self.selected_cells) < 2:
            messagebox.showinfo("Интерполяция", "Выделите прямоугольник из нескольких ячеек (клик + Shift-клик).")
            return
        rs = [r for r, _ in self.selected_cells]
        cs = [c for _, c in self.selected_cells]
        r0, r1 = min(rs), max(rs)
        c0, c1 = min(cs), max(cs)
        v00 = self._read_cell_raw(spec, r0, c0)
        v01 = self._read_cell_raw(spec, r0, c1)
        v10 = self._read_cell_raw(spec, r1, c0)
        v11 = self._read_cell_raw(spec, r1, c1)
        self._push_undo()
        for r in range(r0, r1 + 1):
            ty = (r - r0) / (r1 - r0) if r1 > r0 else 0.0
            for c in range(c0, c1 + 1):
                tx = (c - c0) / (c1 - c0) if c1 > c0 else 0.0
                val = (
                    v00 * (1 - tx) * (1 - ty)
                    + v01 * tx * (1 - ty)
                    + v10 * (1 - tx) * ty
                    + v11 * tx * ty
                )
                self._write_cell_raw(spec, r, c, int(round(val)))
        self.dirty = True
        self._update_header_status()
        self._refresh_map_cells()

    # ---------------- Constants & Injector Calculator ----------------
    def _show_constants(self):
        self._clear_grid()
        self.const_vars.clear()
        self.lbl_map_title.configure(text="Константы, лимиты и калькулятор форсунок")
        self.lbl_map_desc.configure(text="Изменения сохраняются в образ после нажатия «Применить константы».")

        fr = tk.Frame(self.grid_inner, bg=BG_DARK, padx=14, pady=10)
        fr.pack(fill=tk.BOTH, expand=True)

        for idx, c in enumerate(CONST_SPECS):
            raw = struct.unpack_from("<H", self.rom32, c["addr"])[0] if c["bits"] == 16 else self.rom32[c["addr"]]
            phys = c["to_phys"](raw)
            tk.Label(fr, text=c["name"], bg=BG_DARK, fg=FG_TEXT, font=("Segoe UI", 9, "bold")).grid(row=idx, column=0, sticky="w", pady=5)
            var = tk.StringVar(value=c["fmt"].format(phys))
            self.const_vars[c["key"]] = var
            tk.Entry(fr, textvariable=var, width=12, bg=BG_CARD, fg=FG_TEXT, insertbackground=FG_TEXT,
                     font=("Consolas", 10)).grid(row=idx, column=1, padx=10, pady=5)
            tk.Label(fr, text=c["hint"], bg=BG_DARK, fg=FG_DIM, font=("Segoe UI", 8)).grid(row=idx, column=2, sticky="w", pady=5)

        btn_apply = tk.Button(fr, text="Применить константы в прошивку", command=self._apply_constants,
                              bg=ACCENT, fg="#ffffff", relief=tk.FLAT, padx=12, pady=6)
        btn_apply.grid(row=len(CONST_SPECS), column=0, columnspan=2, sticky="w", pady=12)

        # Калькулятор форсунок
        calc_fr = tk.Frame(fr, bg=BG_CARD, padx=12, pady=10)
        calc_fr.grid(row=len(CONST_SPECS) + 1, column=0, columnspan=3, sticky="ew", pady=12)
        tk.Label(calc_fr, text="Калькулятор Injector Constant под новые форсунки",
                 bg=BG_CARD, fg=FG_TEXT, font=("Segoe UI", 9, "bold")).grid(row=0, column=0, columnspan=3, sticky="w")
        tk.Label(calc_fr, text="Производительность новых форсунок (cc/min):", bg=BG_CARD, fg=FG_DIM).grid(row=1, column=0, sticky="w", pady=6)
        self.cc_var = tk.StringVar(value="192")
        tk.Entry(calc_fr, textvariable=self.cc_var, width=10, bg=BG_PANEL, fg=FG_TEXT, font=("Consolas", 10)).grid(row=1, column=1, padx=8)
        tk.Button(calc_fr, text="Пересчитать и подставить", command=self._calc_injector_const,
                  bg=OK_COLOR, fg="#ffffff", relief=tk.FLAT, padx=10, pady=4).grid(row=1, column=2, padx=4)

    def _calc_injector_const(self):
        try:
            cc = float(self.cc_var.get().replace(",", "."))
            if cc <= 0:
                raise ValueError
            new_const = int(round(43478.0 * 152.0 / cc))
            self.const_vars["inj_const"].set(str(new_const))
        except ValueError:
            messagebox.showerror("Ошибка", "Введите корректную производительность в cc/min (например 192 или 240).")

    def _apply_constants(self):
        self._push_undo()
        try:
            for c in CONST_SPECS:
                val = float(self.const_vars[c["key"]].get().replace(",", "."))
                raw = c["to_raw"](val)
                if c["bits"] == 16:
                    raw = max(0, min(65535, raw))
                    struct.pack_into("<H", self.rom32, c["addr"], raw)
                else:
                    raw = max(0, min(255, raw))
                    self.rom32[c["addr"]] = raw
        except ValueError:
            messagebox.showerror("Ошибка", "Проверьте числовые значения констант.")
            return
        self.dirty = True
        self._update_header_status()
        messagebox.showinfo("Готово", "Константы обновлены в буфере прошивки.")

    # ---------------- K-line Serial Logger & Online Trim ----------------
    def toggle_connect(self):
        if self.ser is not None:
            self._disconnect()
        else:
            self._connect()

    def _connect(self):
        if not HAS_SERIAL:
            messagebox.showerror("pyserial не установлен", "Установите pyserial командой:\npy -m pip install pyserial")
            return
        port = self.port_var.get().strip()
        try:
            self.ser = serial.Serial(port, baudrate=BAUD_RATE, bytesize=8, parity="N", stopbits=1, timeout=0.05)
        except Exception as exc:
            messagebox.showerror("Ошибка COM-порта", f"Не удалось открыть {port}:\n{exc}")
            self.ser = None
            return

        if self.var_csv.get():
            fname = f"m31_log_{time.strftime('%Y%m%d_%H%M%S')}.csv"
            self.csv_file = open(fname, "w", newline="", encoding="utf-8")
            self.csv_writer = csv.writer(self.csv_file)
            self.csv_writer.writerow(["time", "rpm", "maf_raw", "maf_kgh", "load_raw", "ti_ms", "ign_deg",
                                      "clt_c", "vbat", "tps_pct", "o2_v", "mode_hex", "cut_hex", "fuel_trim", "ign_trim"])

        self.rx_stop.clear()
        self.rx_thread = threading.Thread(target=self._rx_loop, daemon=True)
        self.rx_thread.start()
        self.btn_conn.configure(text="Отключить", bg=ERR_COLOR)
        self.lbl_conn_stat.configure(text=f"Подключено ({port})", fg=OK_COLOR)

    def _disconnect(self):
        self.rx_stop.set()
        if self.rx_thread:
            self.rx_thread.join(timeout=0.5)
        if self.ser:
            try:
                self.ser.close()
            except Exception:
                pass
            self.ser = None
        if self.csv_file:
            self.csv_file.close()
            self.csv_file = None
            self.csv_writer = None
        self.btn_conn.configure(text="Подключить", bg=OK_COLOR)
        self.lbl_conn_stat.configure(text="Отключено", fg=FG_DIM)

    def _rx_loop(self):
        buf = bytearray()
        while not self.rx_stop.is_set() and self.ser:
            try:
                chunk = self.ser.read(128)
            except Exception:
                break
            if chunk:
                buf.extend(chunk)
                while len(buf) >= FRAME_LEN:
                    idx = buf.find(b"\xAA\x55")
                    if idx < 0:
                        buf = buf[-1:]
                        break
                    if idx > 0:
                        del buf[:idx]
                    if len(buf) < FRAME_LEN:
                        break
                    pkt = bytes(buf[:FRAME_LEN])
                    if (sum(pkt[2:19]) & 0xFF) == pkt[19]:
                        del buf[:FRAME_LEN]
                        self.rx_queue.put(pkt)
                    else:
                        del buf[:2]

    def _poll_rx_queue(self):
        latest = None
        while True:
            try:
                latest = self.rx_queue.get_nowait()
            except queue.Empty:
                break
        if latest is not None:
            self._handle_packet(latest)
        self.after(40, self._poll_rx_queue)

    def _handle_packet(self, pkt: bytes):
        rpm_raw, maf_raw, load_raw, ti_raw = struct.unpack_from("<HHHH", pkt, 2)
        ign_raw, clt_raw, vbat_raw, tps_raw, o2_raw, mode_b, cut_b, ftrim, itrim = pkt[10:19]

        rpm = rpm_raw / 4.0
        maf_kgh = maf_raw / 8.0
        load_val = load_raw >> 8
        ti_ms = ti_raw * 0.002
        ign_deg = ign_raw * 0.75 - 22.5
        clt_c = clt_raw * 0.75 - 48.0
        vbat = vbat_raw * 0.068
        tps_pct = tps_raw * 100.0 / 255.0
        o2_v = o2_raw * 5.0 / 255.0

        self.last_telem = {
            "rpm": rpm, "maf_raw": maf_raw, "maf_kgh": maf_kgh,
            "load_val": load_val, "ign_deg": ign_deg,
            "ftrim": ftrim, "itrim": itrim,
        }

        self.tel_labels["rpm"].configure(text=f"{rpm:.0f}")
        self.tel_labels["maf"].configure(text=f"{maf_kgh:.1f}")
        self.tel_labels["load"].configure(text=f"{load_val}")
        self.tel_labels["ti"].configure(text=f"{ti_ms:.2f}")
        self.tel_labels["ign"].configure(text=f"{ign_deg:.1f}°")
        self.tel_labels["clt"].configure(text=f"{clt_c:.1f}°C")
        self.tel_labels["vbat"].configure(text=f"{vbat:.2f} В")
        self.tel_labels["tps"].configure(text=f"{tps_pct:.0f}%")
        self.tel_labels["o2"].configure(text=f"{o2_v:.2f} В")
        self.tel_labels["mode"].configure(text=f"0x{mode_b:02X} / 0x{cut_b:02X}")

        self._update_trim_labels(ftrim, itrim)
        self._trace_live_cell(rpm, load_val, maf_raw)

        if self.csv_writer:
            self.csv_writer.writerow([
                f"{time.time():.3f}", f"{rpm:.0f}", maf_raw, f"{maf_kgh:.1f}",
                load_val, f"{ti_ms:.3f}", f"{ign_deg:.2f}", f"{clt_c:.1f}",
                f"{vbat:.2f}", f"{tps_pct:.1f}", f"{o2_v:.2f}",
                f"0x{mode_b:02X}", f"0x{cut_b:02X}", f"0x{ftrim:02X}", f"0x{itrim:02X}",
            ])

    def _update_trim_labels(self, ftrim: int, itrim: int):
        fpct = (ftrim - 0x80) / 128.0 * 100.0
        ideg = (itrim - 0x80) * 0.75
        self.lbl_fuel_trim.configure(text=f"Топливо (0x4304): {fpct:+.1f}% (0x{ftrim:02X})")
        self.lbl_ign_trim.configure(text=f"УОЗ (0x4306): {ideg:+.2f}° (0x{itrim:02X})")

    def _send_write(self, addr: int, value: int):
        if not self.ser:
            messagebox.showinfo("K-line не подключён", "Сначала подключитесь к COM-порту.")
            return
        pkt = bytes([0x57, addr & 0xFF, (addr >> 8) & 0xFF, value & 0xFF])
        self.ser.write(pkt)

    def set_fuel_trim(self, val: int):
        new_v = max(0x20, min(0xFF, int(val)))
        delta = 0 if val == 0x80 else (new_v - self.fuel_target)
        self.fuel_target = new_v
        if not self.ser:
            messagebox.showinfo("K-line не подключён", "Сначала подключитесь к COM-порту.")
            return
        for i in range(64):
            self.live_fuel_ram[i] = 0x80 if val == 0x80 else max(0x20, min(0xFF, self.live_fuel_ram[i] + delta))
            addr = 0x4148 + i
            self.ser.write(bytes([0x57, addr & 0xFF, (addr >> 8) & 0xFF, self.live_fuel_ram[i]]))
            time.sleep(0.004)
        if isinstance(self.current_spec, dict) and self.current_spec.get("id") == "live_fuel_8x8":
            self._refresh_map_cells()

    def set_ign_trim(self, val: int):
        new_v = max(0x40, min(0xC0, int(val)))
        delta = 0 if val == 0x80 else (new_v - self.ign_target)
        self.ign_target = new_v
        if not self.ser:
            messagebox.showinfo("K-line не подключён", "Сначала подключчитесь к COM-порту.")
            return
        for i in range(36):
            self.live_ign_ram[i] = 0x80 if val == 0x80 else max(0x40, min(0xC0, self.live_ign_ram[i] + delta))
            addr = 0x4369 + i
            self.ser.write(bytes([0x57, addr & 0xFF, (addr >> 8) & 0xFF, self.live_ign_ram[i]]))
            time.sleep(0.004)
        if isinstance(self.current_spec, dict) and self.current_spec.get("id") == "live_ign_6x6":
            self._refresh_map_cells()

    def _trace_live_cell(self, rpm: float, load_val: int, _maf_raw: int):
        spec = self.current_spec
        if not isinstance(spec, dict) or not spec.get("trace"):
            return
        tmode = spec["trace"]
        if tmode in ("rpm_load", "rpm_only"):
            rpms = [float(x) for x in self._resolve_axis(spec["x_axis"])]
            c = min(range(len(rpms)), key=lambda i: abs(rpms[i] - rpm))
            if tmode == "rpm_load":
                loads = [float(x) for x in self._resolve_axis(spec["y_axis"])]
                r = min(range(len(loads)), key=lambda i: abs(loads[i] - load_val))
            else:
                r = 0
        else:
            return

        if self.last_traced_cell and self.last_traced_cell in self.cell_widgets:
            pr, pc = self.last_traced_cell
            if (pr, pc) not in self.selected_cells:
                self.cell_widgets[(pr, pc)].configure(relief=tk.FLAT)
        if (r, c) in self.cell_widgets:
            self.cell_widgets[(r, c)].configure(relief=tk.SOLID, highlightbackground=ACCENT_LIVE)
            self.last_traced_cell = (r, c)

    def apply_live_trim_to_map(self):
        spec = self.current_spec
        if not isinstance(spec, dict) or not self.has_rom:
            messagebox.showinfo("Применить трим", "Откройте карту топлива или УОЗ.")
            return
        if spec["id"].startswith("fuel"):
            factor = self.fuel_target / 128.0
            self.scale_selected(factor)
        elif spec["id"].startswith("ign"):
            delta_deg = (self.ign_target - 0x80) * 0.75
            self._push_undo()
            for r, c in self._target_cells():
                cur = spec["to_phys"](self._read_cell_raw(spec, r, c))
                self._write_cell_raw(spec, r, c, spec["to_raw"](cur + delta_deg))
            self.dirty = True
            self._update_header_status()
            self._refresh_map_cells()
        else:
            messagebox.showinfo("Применить трим", "Онлайн-трим применяется к картам топлива или УОЗ.")

    def _on_close(self):
        self._disconnect()
        self.destroy()


def main():
    init_bin = sys.argv[1] if len(sys.argv) > 1 else None
    init_port = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_PORT
    app = M31Studio(init_bin=init_bin, init_port=init_port)
    app.mainloop()


if __name__ == "__main__":
    main()
