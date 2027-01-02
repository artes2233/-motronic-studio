"""Read-only 7951 instruction trace and independently checked arithmetic."""
import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FW = ROOT / "firmware/7951"
MAPS = ROOT / "studio/app/data/maps.json"
PINS = {
    "firmware/7951/7951.bin": "57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822",
    "firmware/7951/mask.bin": "5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8",
    "studio/app/data/maps.json": "c37c8697ff9f1d8dc31bf9a6591317e00d208fbd3886e448c493aa29ec126ae6",
    "tools/worker12/core58.inc": "11894fafef34b5bbb57c89b4cbc3ff10a7cc95b7d29050e21552ec3bb09d9cb1",
    "tools/worker12/board.inc": "25324fa3fdbd1bbd3e1788c09d4e6c97f46f621adee5f8da040cd97550dbd5ff",
    "tools/worker12/plant_m50.inc": "332bd4d5b38261bc51ea247848f25e17bae9f530a9188eb443b9775c5400dc3e",
    # Qualified 7951 warm/cold trace parity: old 733c92ea.. vs 97c19823..
    # exact raw streams and decoded sessions equal, all independent tests pass.
    "tools/worker12/worker_12mhz_coupled_m50.cpp": "97c198231ebdfd02ad18193483464d6b0011580f5805c542f370cf26466e8747",
    "tools/worker12/why.inc": "15cf5e7a567f360f825c15f75d16589c71ca368a1e3f9c8cf972990f9638456a",
}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def verify():
    for name, expected in PINS.items():
        raw = (ROOT / name).read_bytes()
        if not name.endswith(".bin"):
            raw = raw.replace(b"\r\n", b"\n")
        check(hashlib.sha256(raw).hexdigest() == expected, f"Wrong version: {name}")


@dataclass
class Event:
    t: int
    pc: int
    v: list


def row(e, title, text, gap=False):
    return [title, text, f"{e.pc:04X}", e.t, gap]


def deg(n):
    return f"{n or 0:.2f}".replace(".", ",").rstrip("0").rstrip(",") + "°"


def angle(raw):
    return deg(78 - raw * .75)


def signed(word):
    return word if word < 32768 else word - 65536


class Decoder:
    def __init__(self):
        self.rom = (FW / "7951.bin").read_bytes()
        self.maps = {}
        for m in json.loads(MAPS.read_text(encoding="utf-8")):
            if m["id"] in (25, 26, 27, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 57, 58):
                header = 32768 + m["addr"] - sum(2 + len(a["raw"]) for a in m["axes"])
                self.maps[header] = m
        self.ev = {}
        self.target = self.d4 = self.e2 = None
        self.terms = []
        self.fuel, self.spark = [], []
        self.frames = 0

    def table(self, e, offset):
        header, *addresses = e.v[offset:]
        m = self.maps.get(header)
        if not m:
            return f"Таблица 0x{header:04X}", "Нет совпадения заголовка", True
        start = 32768 + m["addr"]
        body = range(start, start + m["rows"] * m["cols"])
        inside = [f"{a:04X}={self.rom[a-32768]}" for a in addresses if a in body]
        extra = [f"{a:04X}" for a in addresses if a not in body]
        info = "Чтения " + ", ".join(inside) if inside else "Нет чтений тела"
        if extra:
            info += " · за границей тела " + ", ".join(extra)
        return f"№{m['id']} · {m['title']}", info, not inside

    def target_step(self, tag, e):
        h, v = self.ev, e.v
        if tag == "ZERO":
            self.terms = []
            self.acc = v[0]
            check(v == [104, 0xea48], "Unexpected angular reference")
        elif tag in ("INITIAL", "ADD", "CODE"):
            src = h.pop("VARIANT" if tag == "CODE" else "LOOKUP")
            if tag == "CODE":
                name, note, gap = "Вариант AM", f"ПЗУ {src.v[1]:04X}", False
            else:
                name, note, gap = self.table(src, 1)
            x = src.v[0]
            self.acc += 30 - x
            check(self.acc + 32768 == v[0], "Spark accumulator mismatch")
            self.terms.append(row(src, name, f"({x} − 30) × 0,75 = {deg((x-30)*.75)} · {note}", gap))
        elif tag == "LATER":
            share, retard = h.pop("SHARE"), h.pop("RETARD")
            a, b = share.v[0], retard.v[0]
            check(a*b == retard.v[1] and a*b//256 == v[1], "Retard product")
            self.acc += v[1]
            check(self.acc + 32768 == v[0], "Retard accumulator")
            name, info, gap = self.table(share, 1)
            name2, info2, gap2 = self.table(retard, 2)
            self.terms += [row(share, name, f"{a}/256 · {info}", gap),
                           row(retard, name2, f"−⌊{a} × {b}/256⌋ × 0,75 = {deg(-.75*v[1])} · {info2}", gap2)]
        elif tag == "TARGET":
            check(max(0, min(255, self.acc)) == v[0], "Target mismatch")
            self.target = (v[0], self.terms + [row(e, "Цель 0xAD", f"RAW {v[0]} → {angle(v[0])}")])

    def spark_end(self, e):
        h = self.ev
        ae, ad, af, cd, d2, index = e.v
        rows = (list(self.target[1]) if self.target and ad == self.target[0] else
                [row(e, "Цель 0xAD", "Нет связанного расчёта", True)])
        follow = h.pop("FOLLOW", None)
        a = h.pop("AF", None)
        check(a is None or a.v[0] == af, "AF changed")
        desc = f"{angle(follow.v[1])} → " if follow and follow.v[0] == ad else ""
        rows.append(row(a or e, "Промежуточный угол 0xAF" if a else "0xAF · нет новой выборки",
                        desc + angle(af) + f" · отличие от цели {deg((ad-af)*.75)}", a is None))
        trim = h.pop("TRIM")
        total, x = trim.v
        check((32768 + af + x) % 65536 == total, "Trim mismatch")
        rows.append(row(trim, "Поправка 0x4623", deg(-.75*signed(x))))
        if "TRIM2" in h:
            y, address = h.pop("CYL").v
            total = (total + y) % 65536
            b = h.pop("TRIM2")
            check(total == b.v[0], "Cylinder trim mismatch")
            rows.append(row(b, f"Поправка по каналу · {address:04X}", deg(-.75*signed(y))))
        if "IDLE_SUM" in h:
            target, actual, diff = h.pop("IDLE").v
            cell, correction = h.pop("IDLE_CELL").v
            idle = h.pop("IDLE_SUM")
            early = idle.pc == 0xe71e
            base = 0xee34 if early else 0xee40
            check(signed(diff) == target - actual and base <= cell < base + 12 and
                  self.rom[cell-32768] == correction, "Idle lookup mismatch")
            total += -correction if early else correction
            check(total == idle.v[0], "Idle correction mismatch")
            rows.append(row(idle, "Удержание ХХ · №487" if early else "Удержание ХХ · №488",
                            f"Цель {10*target}, расчёт {10*actual} об/мин · {cell:04X} = {correction} · " +
                            deg((1 if early else -1)*.75*correction)))
        b = h.pop("BOUNDS")
        high, low, before = b.v
        if before != total:
            rows.append(row(b, "Дополнительный сдвиг", deg((total-before)*.75) +
                            " · источник пока не установлен", True))
        check(low <= high and min(high, max(low, before-32768)) == ae, "AE clamp mismatch")
        rows.append(row(b, "Пределы №253 и №252", f"{angle(high)} … {angle(low)} · до ограничения {angle(before-32768)}"))
        rows.append(row(e, "Результат 0xAE", f"78 − 0,75 × {ae} = {angle(ae)}"))
        self.spark.append(dict(t=e.t, raw=ae, target=ad, af=af, rpm=cd*40, load=d2*.05,
                               channel=index, rows=rows))

    def factor(self, tag, e):
        h, v = self.ev, e.v
        if tag == "D4":
            mix, scale = h.pop("MIX", None), h.pop("SCALED", None)
            rows = []
            if mix and scale:
                x, y, hi, lo = mix.v[:4]
                z, shift = scale.v
                check(x*y == hi*65536+lo and 0 <= shift <= 16 and
                      (x*y << shift) >> 16 == z == v[0], "Map product mismatch")
                name, note, gap = self.table(mix, 4)
                rows.append(row(mix, name, f"×{y/32768:.5f} · {note}", gap))
                rows.append(row(e, "Коэффициент 0x44D4",
                                f"⌊{x} × {y} / {1 << (16-shift)}⌋ = {z} · вход {x} взят из R1E"))
            else:
                rows.append(row(e, "0x44D4", f"{v[0]} · нет подтверждённого результата таблицы", True))
            self.d4 = v[0], rows
        elif tag == "COMBINE":
            self.pending = self.d4
        elif tag == "E2":
            c, norm = h.pop("COMBINE"), h.pop("NORM")
            d, k, slow, learn, fast = c.v
            rows = (list(self.pending[1]) if self.pending and self.pending[0] == d else
                    [row(c, "Вход 0x44D4", f"{d} · предыдущий расчёт не найден", True)])
            if (h["SLOW"].v == [slow] and h["LEARN"].v == [learn, (slow-32768+learn) % 65536]
                    and h["FAST"].v == [fast, k] and (slow-32768+learn+fast) % 65536 == k):
                rows.append(row(c, "Коррекции смеси · 44DE, 44EA, 4114",
                                f"{fast} + ({slow} − 32768) + ({signed(learn)}) ≡ {k} по модулю 65536"))
            else:
                rows.append(row(c, "Регистр R20", f"{k} · вклад компонентов не разделён", True))
            shift, z = norm.v
            check(0 <= shift <= 16 and d*k >> (16-shift) == z == v[0], "E2 product mismatch")
            rows.append(row(e, "Общий множитель 0x44E2", f"⌊{d} × {k} / {1 << (16-shift)}⌋ = {z}"))
            self.e2 = z, rows
        elif tag == "MULT":
            self.used = self.e2

    def fuel_end(self, e):
        h = self.ev
        f0, f1, cmd, lo, hi, latch, seq = e.v
        self.frames += 1
        check(seq == self.frames, "Frame sequence")
        result = h.pop("FUEL")
        check(lo + 256*hi == latch == result.v[0], "Frame differs from RAM")
        mul, shift = h.pop("MULT"), h.pop("SHIFT")
        x, y, upper, lower = mul.v
        check(x*y == upper*65536+lower, "Fuel product mismatch")
        rows = (list(self.used[1]) if self.used and self.used[0] == y else
                [row(mul, "Вход 0x44E2", f"{y} · начало расчёта не прослежено", True)])
        if "BASE" in h:
            base, div, d0, filt = (h.pop(k) for k in ("BASE","DIV","D0","FILTER"))
            a, b = base.v
            d, q = div.v
            check(d > 0 and 2*a*b//d == q, "Base division mismatch")
            rows.append(row(div, "База · №102, 008C, 4472", f"⌊2 × {a} × {b} / {d}⌋ = {q}"))
            k = filt.v[0]
            rows.append(row(filt, "Обработка нагрузки", f"44D0 = {d0.v[0]} → 44CE = {k} · наблюдаемые значения"))
            gain = h.pop("GAIN", None)
            g = gain.v[0] if gain else 128
            if k*g//128 == x:
                rows.append(row(gain or mul, "Вход R42", f"⌊{k} × {g}/128⌋ = {x}" if gain else f"R42 = 44CE = {x}"))
            else:
                rows.append(row(mul, "Вход R42", f"{x} · дополнительная обработка не разобрана", True))
        else:
            rows.append(row(mul, "Вход R42", f"{x} · начальная ветвь расчёта", True))
        bits, z, carry = shift.v
        check(0 <= bits <= 31 and x*y >> bits == z+65536*carry, "Fuel shift mismatch")
        pre = h.pop("PRE").v[0]
        check(not carry and z == pre, "Unresolved shift overflow")
        rows.append(row(shift, "Масштабирование", f"⌊{x} × {y} / 2^{bits}⌋ = {z}"))
        for tag, title in [("PLUS","Поправка R38"),("MORE","Поправка 0x455A")]:
            if tag in h:
                add = h.pop(tag)
                inc, value = add.v
                ok = (z + inc) % 65536 == value
                text = f"{z} + ({signed(inc)}) = {value}" if ok else f"Результат {value} · вход не прослежен"
                rows.append(row(add, title, text, not ok))
                z = value
        minimum, before = h.pop("MIN").v
        check(max(minimum,before) == latch, "Fuel floor mismatch")
        if z != before:
            rows.append(row(result, "До ограничения", f"{z} → {before} · источник не установлен", True))
        rows.append(row(result, "Минимум №203 → 0x44D8", f"max({minimum}, {before}) = {latch} RAW"))
        packet = " ".join(f"{n:02X}" for n in e.v[:5])
        rows.append(row(e, "Кадр 0x6040", f"{packet} · {lo} + 256 × {hi} = {latch} RAW"))
        cut, start = bool(cmd & 64), bool(cmd & 128)
        delivered = 0 if cut else latch * (4 if start else 1)
        self.fuel.append(dict(t=e.t, seq=seq, raw=latch, cut=cut, start=start,
                              delivered=delivered, channel=cmd & 7, rows=rows))

    def decode(self, raw, mode):
        lines = raw.splitlines()
        check(lines and lines.pop() == "DONE", "Incomplete trace")
        slots, last = [], 0
        for line in lines:
            t, pc, name, *values = line.split()
            e = Event(int(t), int(pc), list(map(int, values)))
            check(e.t >= last, "Time reversal")
            last = e.t
            self.ev[name] = e
            if name in ("ZERO","INITIAL","ADD","LATER","CODE","TARGET"):
                self.target_step(name, e)
            elif name in ("D4","COMBINE","E2","MULT"):
                self.factor(name, e)
            elif name == "SPARK":
                self.spark_end(e)
            elif name == "FRAME":
                self.fuel_end(e)
            elif name == "SLOT":
                i, pedal, brake, rpm, ect, stream, ae = e.v
                check(i == len(slots)+1 and stream == self.frames, "Slot sequence")
                if self.spark:
                    check(self.spark[-1]["raw"] == ae, "Unexpected end-of-slot angle")
                phase = next(label for end, label in [(10,"Зажигание"),(30,"Пуск"),(90,"ХХ"),
                             (140,"Нагрузка"),(190,"Полный газ"),(270,"Сброс")] if i <= end)
                slots.append(dict(t=e.t, phase=phase, pedal=pedal, brake=brake, rpm=rpm,
                                  ect=ect/10, spark=self.spark, fuel=self.fuel))
                self.spark, self.fuel = [], []
        check(len(slots) == {"cold":90, "warm":270}[mode] and name == "SLOT", "Missing slots")
        return slots


def export(runs, folder):
    verify()
    data = {"schema":1, "pins":PINS, "sessions":{}}
    for mode, trace in runs.items():
        slots = Decoder().decode(trace, mode)
        data["sessions"][mode] = slots
        for kind in ("spark", "fuel"):
            events = [e for s in slots for e in s[kind]]
            gaps = sum(any(r[4] for r in e["rows"]) for e in events)
            print(mode, kind, len(events), "with unresolved stages:", gaps)
    raw = json.dumps(data, separators=(",",":"), ensure_ascii=False, allow_nan=False)
    page = (HERE/"view.html").read_text(encoding="utf-8")
    check(page.count("/*TRACE*/null") == 1, "Missing template marker")
    folder.mkdir(parents=True, exist_ok=False)
    for mode, trace in runs.items():
        (folder/f"{mode}.trace").write_text(trace, encoding="ascii")
    (folder/"trace.json").write_text(raw, encoding="utf-8")
    (folder/"index.html").write_text(page.replace("/*TRACE*/null", raw.replace("<",r"\u003c")),
                                     encoding="utf-8")
    print((folder/"index.html").resolve())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pedal", type=int, default=18)
    p.add_argument("--brake", type=int, default=45)
    p.add_argument("--out", type=Path, default=Path("explain7951"))
    p.add_argument("--cxx", default=os.environ.get("CXX","g++"))
    args = p.parse_args()
    check(not args.out.exists(), "Choose a new --out directory")
    check(0 <= args.pedal <= 100 and 0 <= args.brake <= 400, "Invalid pedal or brake")
    verify()
    runs = {}
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp)/"trace.exe"
        subprocess.run([args.cxx,"-std=c++17","-O2","trace.cpp","-o",str(exe)],
                       cwd=HERE, check=True)
        for mode in ("warm","cold"):
            runs[mode] = subprocess.run([str(exe),mode,str(args.pedal),str(args.brake)],
                                        cwd=FW, stdout=subprocess.PIPE,
                                        check=True, text=True, timeout=300).stdout
    export(runs,args.out)


if __name__ == "__main__":
    main()
