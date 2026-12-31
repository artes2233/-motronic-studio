#!/usr/bin/env python3
"""Spark angles of an M50 with another stroke, above all the 3.0 with crank, rods and pistons of the M54B30 in the block and under the head of the M50.

The flame is the one spark.py finds for the 2.5 from the map of BMW; only sizes and valve times change. Load is given in ms of the 2.5, that is as filling: 7.4 ms means the same
filling in every engine. The angle for a petrol is the one whose knock integral equals that of the 2.5 with the factory angle of 405 on 95 at the same speed and filling.
Nothing of this was measured on such an engine. Usage: stroker.py [compression]"""
import ctypes, sys
import numpy as np
import spark as M
M.LIB.size.argtypes = [ctypes.c_double] * 4

def engine(stroke=.075, rod=.135, ratio=10., late=0., bore=.084):
    """Makes the model this engine; returns what the late intake cam (crank degrees) changes. The overlap after Fox: 32 degrees in the M50, less with a late cam, and spread over a larger cylinder."""
    M.LIB.size(bore, stroke, rod, ratio); f = lambda d: 107 + 7.8 * d + d * d
    return dict(IVC=-139. + late, overlap=f(max(0., 32 - late)) / f(32) * .075 * .084 ** 2 / (stroke * bore ** 2))

def with_engine(kw, e):
    return dict(kw, IVC=e['IVC'], OF=kw['OF'] * e['overlap'])

def fits():
    """The eight flames of spark.py, each fitted on the 2.5."""
    engine(); part = M.spark_map(open(M.STOCK, 'rb').read(), 58); n, l = np.meshgrid(part[0], part[1], indexing='ij'); cells = (n >= 2200) & (n <= 6100) & (l >= 2) & (l <= 4.6)
    return [dict(M.BASE, **M.fit(part, cells, base)[0]) for _, base in M.VARIANTS]

def table(rpm, load, sizes, flames, rons=(92., 95., 98.), lam=M.RICH):
    """For every flame: the best angle and the angles with the knock margin the factory has on 95."""
    rom = open(M.STOCK, 'rb').read(); full = M.spark_map(rom, 57); fac = M.at(full, rpm, load); best = []; safe = {r: [] for r in rons}; a = np.arange(-8, 50, 1.)
    for kw in flames:
        engine(); want = M.sim(rpm, load, fac, lam, **kw)['knock']; k2 = with_engine(kw, engine(**sizes)); best.append(M.best(rpm, load, lam, **k2)[0])
        k = np.maximum.accumulate(M.sim(rpm[None], load[None], np.broadcast_to(a[:, None], (a.size, rpm.size)), lam, **k2)['knock'], 0)
        for r in rons: safe[r].append([np.interp(want[j] * (r / 95.) ** 3.402, k[:, j], a) for j in range(rpm.size)])
    engine(); return fac, np.array(best), {r: np.array(v) for r, v in safe.items()}

if __name__ == '__main__':
    ratio = float(sys.argv[1]) if len(sys.argv) > 1 else 10.1; flames = fits(); rpm = np.array([1520, 2040, 2480, 3000, 3520, 4040, 4520, 5000, 5400, 6040, 6480.])
    for name, sizes in (('2.5 itself', {}), (f'3.0, {ratio}:1, cams of BMW', dict(stroke=.0896, ratio=ratio)), (f'3.0, {ratio}:1, intake cam 15 later', dict(stroke=.0896, ratio=ratio, late=15.))):
        for load in (6.6, 7.4, 8.2):
            fac, best, safe = table(rpm, np.full(rpm.size, load), sizes, flames); print(f'\n{name}, filling as {load} ms\n rpm  405   best (from..to)      92     95     98')
            for i, n in enumerate(rpm): print(f'{n:5.0f} {fac[i]:5.1f}  {np.median(best[:, i]):5.1f} ({best[:, i].min():.1f}..{best[:, i].max():.1f})  ' + '  '.join(f'{np.median(v[:, i]):5.1f}' for v in safe.values()))
