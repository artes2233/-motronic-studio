#!/usr/bin/env python3
"""What the position of the camshafts of the M50B25 without VANOS changes: torque at full throttle, vacuum and burnt gas at idle.

valves.cpp: one cylinder with the waves in its pipes. The filling of a car's recording (0.85 at 3000 to 0.99 at 5400 rpm) comes out within 10 %; only differences between
two positions are to be used, and only those that seven variants of the pipes and valves agree on.
BMW: intake 240 degrees, 9.7 mm, 19 before to 41 after; exhaust 228, 8.8 mm, 35 before to 13 after; both centres 101. With VANOS: 228/228, 9 mm, intake 110 to 85, exhaust 101.
Usage: valve_timing.py        Needs g++."""
import os, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); OLD, NEW = (240, 9.7, 228, 8.8), (228, 9.0, 228, 9.0)
CASES = [('без VANOS, завод', 101, 101, OLD), ('сужено на 4 и 4', 105, 105, OLD), ('сужено на 7,5 и 7,5', 108.5, 108.5, OLD), ('VANOS поздно', 110, 101, NEW), ('VANOS рано', 85, 101, NEW),
         ('впуск позже на 10', 111, 101, OLD), ('впуск позже на 16', 117, 101, OLD), ('впуск раньше на 5', 96, 101, OLD), ('впуск раньше на 10', 91, 101, OLD)]
RPM = [1000, 1500, 2000, 2500, 3000, 3500, 4000, 4500, 5000, 5500, 6000, 6500]
SETS = [(), ('inL=0.34',), ('inL=0.46',), ('exL=0.35',), ('exL=0.8',), ('ramp=8',), ('ramp=26',)]

def main():
    exe = os.path.join(tempfile.mkdtemp(prefix='m50-'), 'valves'); subprocess.run(['g++', '-O3', '-std=c++17', '-o', exe, os.path.join(HERE, 'valves.cpp')], check=True)
    def run(rpm, bar, intake, exhaust, cams, keys=()):
        o = subprocess.run([exe, str(rpm), f'{bar:.4f}', str(intake), str(exhaust), *map(str, cams), *keys], capture_output=True, text=True, check=True).stdout.split(); return {o[i]: float(o[i + 1]) for i in range(2, len(o), 2)}
    def idle(c, air=14.0, rpm=800):
        lo, hi = .15, .9
        for _ in range(12): mid = (lo + hi) / 2; lo, hi = (mid, hi) if run(rpm, mid, *c[1:])['kgh'] < air else (lo, mid)
        return 1.013 - mid, run(rpm, mid, *c[1:])['resid']
    jobs = [(s, c, n) for s in SETS for c in CASES for n in RPM]
    with ThreadPoolExecutor(os.cpu_count()) as ex:
        nm = dict(zip(((s, c[0], n) for s, c, n in jobs), ex.map(lambda j: run(j[2], .99, *j[1][1:], j[0])['nm'], jobs))); still = list(ex.map(idle, CASES))
    print('Момент против заводского, %, середина семи вариантов\n' + ' ' * 22, *[f'{n:6d}' for n in RPM])
    for c in CASES: print(c[0].ljust(22), *[f"{sorted(100 * (nm[s, c[0], n] / nm[s, CASES[0][0], n] - 1) for s in SETS)[len(SETS) // 2]:+6.1f}" for n in RPM])
    print('\nХолостой ход, 800 об/мин, 14 кг/ч, на уровне моря')
    for c, (vac, burnt) in zip(CASES, still): print(c[0].ljust(22), f'перекрытие {(c[3][0] + c[3][2]) / 2 - c[1] - c[2]:.0f}°, разрежение {vac:.2f} бар ({vac * 29.53:.1f} дюйма), выхлопа в цилиндре {burnt * 100:.0f} %')

if __name__ == '__main__': main()
