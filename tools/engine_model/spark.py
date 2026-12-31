#!/usr/bin/env python3
"""Spark angles of the M50B25 by calculation.

The model of one cylinder (cylinder.c) has the real sizes and valve times of the engine. Three numbers of its flame are not known; they are fitted so that the angle of the
highest torque agrees with the map of BMW where knock does not matter: map 58 of 405, 2200-6100 rpm, load 2.0-4.6 ms. Then the model is asked about full throttle.
Eight variants (size of the first flame, heat to the walls, temperature of the charge) are fitted each for itself; their spread is the error that is given.

Not a proof that an angle is safe. The knock integral is only used for differences: how much later on petrol 92 for the knock integral the factory angle has on 95.
Usage: spark.py [another 32 KB chip whose full-throttle map is shown beside] [--csv FILE]
Needs numpy, scipy and gcc."""
import ctypes, json, os, subprocess, sys, tempfile
import numpy as np
from scipy.interpolate import RegularGridInterpolator
from scipy.optimize import least_squares
HERE = os.path.dirname(os.path.abspath(__file__)); STOCK = os.path.join(HERE, '../../firmware/7951/7951.bin')
KEYS = ['cu', 'ck', 'cl', 'cw', 'Tint', 'Tw', 'OF', 'burnt', 'IVC', 'EVO', 'step']
# valve times: intake 19 before - 41 after, exhaust 35 before - 13 after
BASE = dict(cu=.7, ck=.003, cl=1., cw=1., Tint=330., Tw=450., OF=.9, burnt=.93, IVC=-139., EVO=145., step=.5)
VARIANTS = [('first flame 3 mm', {}), ('0.3 mm', dict(ck=.0003)), ('6.5 mm', dict(ck=.0065)), ('9.5 mm', dict(ck=.0095)), ('heat x0.7', dict(cw=.7)), ('heat x1.4', dict(cw=1.4)), ('charge 310 K', dict(Tint=310.)), ('charge 355 K', dict(Tint=355.))]
# full throttle: load by the recording of a car, 1750-5250 rpm; above that an assumption
FULL = ([1750, 2250, 2750, 3250, 3750, 4250, 4750, 5250, 5900, 6500], [6.3, 6.3, 6.6, 6.5, 6.75, 6.85, 7.35, 7.55, 7.2, 6.7]); RICH = .88
ADV = np.arange(-6, 64, 2.); D = np.ctypeslib.ndpointer(float, flags='C')

def library():
    so = os.path.join(tempfile.mkdtemp(prefix='m50-'), 'cylinder.so')
    subprocess.run(['gcc', '-O3', '-march=native', '-fopenmp', '-shared', '-fPIC', '-o', so, os.path.join(HERE, 'cylinder.c'), '-lm'], check=True)
    lib = ctypes.CDLL(so); lib.run.argtypes = [ctypes.c_int] + [D] * 6; return lib
LIB = library()

def sim(rpm, load, adv, lam=1., **kw):
    a = [np.ascontiguousarray(x, float) for x in np.broadcast_arrays(rpm, load, adv, lam)]; shape = a[0].shape
    a = [x.ravel().copy() for x in a]; out = np.zeros((a[0].size, 8)); LIB.run(a[0].size, *a, np.array([dict(BASE, **kw)[k] for k in KEYS], float), out)
    return {k: out[:, i].reshape(shape) for i, k in enumerate(['work', 'ca10', 'ca50', 'ca90', 'peak', 'knock', 'residual', 'hot'])}

def best(rpm, load, lam=1., **kw):
    """The angle of the highest work, and that work."""
    rpm, load, lam = np.broadcast_arrays(*(np.asarray(x, float) for x in (rpm, load, lam))); w = sim(rpm[None], load[None], ADV.reshape((-1,) + (1,) * rpm.ndim), lam[None], **kw)['work'].reshape(ADV.size, -1)
    i = np.clip(np.nanargmax(w, 0), 1, ADV.size - 2); j = np.arange(w.shape[1]); a, b, c = w[i - 1, j], w[i, j], w[i + 1, j]; d = (a - c) / (2 * (a - 2 * b + c))
    return (ADV[i] + 2 * d).reshape(rpm.shape), (b - .25 * (a - c) * d).reshape(rpm.shape)

MAPS = {m['id']: m for m in json.load(open(os.path.join(HERE, '../../studio/app/data/maps.json'), encoding='utf8')) if m['id'] in (57, 58)}

def spark_map(rom, number):
    """Speeds, loads and degrees of map 57 (full throttle) or 58 (driving) of a 405."""
    m = MAPS[number]; n = m['rows'] * m['cols']
    return np.array(m['axes'][0]['raw']) * 40., np.array(m['axes'][1]['raw']) * .05, np.frombuffer(rom[m['addr']:m['addr'] + n], np.uint8).reshape(m['rows'], m['cols']) * .75 - 22.5

def at(m, rpm, load):
    return RegularGridInterpolator(m[:2], m[2])(np.c_[np.clip(rpm, m[0][0], m[0][-1]), np.clip(load, m[1][0], m[1][-1])])

def fit(m, cells, base):
    """Turbulence, eddies and overlap, so that the best angle meets the map in these cells. The weak pull to the starting values only keeps them sensible."""
    n, l = np.meshgrid(m[0], m[1], indexing='ij'); start = np.array([.7, 1., .9]); width = np.array([1., .7, .5])
    def model(y): return dict(base, **dict(zip(('cu', 'cl', 'OF'), start * np.exp(y - 1))))
    def miss(y): return best(n[cells], l[cells], **model(y))[0] - m[2][cells]
    y = least_squares(lambda y: np.r_[miss(y), 1.5 * (y - 1) / width], np.ones(3), diff_step=.05, x_scale=.3, max_nfev=12).x
    return model(y), miss(y)

def later(rpm, load, adv, ron, **kw):
    """The angle that has on petrol `ron` the knock integral `adv` has on 95 (Douaud and Eyzat: the delay goes with (ON/100)^3.402)."""
    a = np.arange(-8, 46, 1.); k = np.maximum.accumulate(sim(rpm[None], load[None], np.broadcast_to(a[:, None], (a.size, rpm.size)), RICH, **kw)['knock'], 0)
    want = sim(rpm, load, adv, RICH, **kw)['knock'] * (ron / 95.) ** 3.402; return np.array([np.interp(want[j], k[:, j], a) for j in range(rpm.size)])

def calculate(other=None):
    """A table over the engine speed at full throttle, each value as the median, the lowest and the highest of the eight variants; and the misses of the fit."""
    rom = open(STOCK, 'rb').read(); part, full = spark_map(rom, 58), spark_map(rom, 57); n, l = np.meshgrid(part[0], part[1], indexing='ij')
    cells = (n >= 2200) & (n <= 6100) & (l >= 2) & (l <= 4.6); half = np.isin(n, part[0][(part[0] >= 2200) & (part[0] <= 6100)][::2])
    unseen = []
    for a, b in ((cells & half, cells & ~half), (cells & ~half, cells & half)): # fitted on every second speed, asked about the others
        kw, _ = fit(part, a, {}); unseen.append(best(n[b], l[b], **kw)[0] - part[2][b])
    rpm = full[0][full[0] >= 1500]; load = np.interp(rpm, *FULL); fac = at(full, rpm, load); oth = at(spark_map(other, 57), rpm, load) if other else None; rows = {}
    def put(name, v): rows.setdefault(name, []).append(v)
    misses = []
    for name, base in VARIANTS:
        kw, miss = fit(part, cells, base); misses.append(np.sqrt((miss ** 2).mean())); m, top = best(rpm, load, RICH, **kw); put('best', m); o = sim(rpm, load, m, RICH, **kw)
        put('best_ca50', o['ca50']); put('burn_10_90', o['ca90'] - o['ca10']); put('later_92', fac - later(rpm, load, fac, 92., **kw)); f = sim(rpm, load, fac, RICH, **kw); put('factory_loss', 100 * (1 - f['work'] / top)); put('factory_peak', f['peak'])
        if other: h = sim(rpm, load, oth, RICH, **kw); put('other_loss', 100 * (1 - h['work'] / top)); put('other_peak', h['peak']); put('other_ron', 95 * (h['knock'] / f['knock']) ** (1 / 3.402))
    return dict(rpm=rpm, load=load, factory=fac, other=oth, fit=np.array(misses), cells=int(cells.sum()), unseen=np.concatenate(unseen), part=part, **{k: np.array(v) for k, v in rows.items()})

if __name__ == '__main__':
    arg = sys.argv[1:]; csv = arg[arg.index('--csv') + 1] if '--csv' in arg else None; files = [a for a in arg if not a.startswith('--') and a != csv]
    r = calculate(open(files[0], 'rb').read() if files else None); names = [k for k in ('best', 'best_ca50', 'burn_10_90', 'later_92', 'factory_loss', 'factory_peak', 'other_loss', 'other_peak', 'other_ron') if k in r]
    print(f"part load: {r['cells']} cells, miss of the eight variants {r['fit'].min():.2f}-{r['fit'].max():.2f} deg rms; cells the fit had not seen: {np.sqrt((r['unseen'] ** 2).mean()):.2f} deg rms, at most {np.abs(r['unseen']).max():.1f}")
    head = ['rpm', 'load_ms', 'factory_deg'] + (['other_deg'] if files else []) + [k + e for k in names for e in ('', '_from', '_to')]; lines = [','.join(head)]
    for i in range(r['rpm'].size):
        v = [r['rpm'][i], r['load'][i], r['factory'][i]] + ([r['other'][i]] if files else []) + [x for k in names for x in (np.median(r[k][:, i]), r[k][:, i].min(), r[k][:, i].max())]; lines.append(','.join(f'{x:.0f}' if j == 0 else f'{x:.2f}' for j, x in enumerate(v)))
    if csv: open(csv, 'w').write('\n'.join(lines) + '\n')
    for i in range(r['rpm'].size): print(f"{r['rpm'][i]:5.0f} rpm {r['load'][i]:.2f} ms  factory {r['factory'][i]:5.1f}" + (f"  other {r['other'][i]:5.1f}" if files else '') + ''.join(f"  {k} {np.median(r[k][:, i]):.1f} ({r[k][:, i].min():.1f}..{r[k][:, i].max():.1f})" for k in names))
