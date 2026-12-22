"""Read-only archival witness verifier. No VM, commands, or threshold interpolation."""
import argparse
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import zipfile

PIN = '2e2a3aa68d36280c805e5b46b211fb120f4348947dff30f108a292db8f59d285'
B25 = '57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
CA24 = {111: (229, 28), 450: (0, 0), 650: (230, -28)}
ROOT = 'agent_4114/'


def require(test, reason):
    if not test:
        raise ValueError(reason)


def one_tape(data, expected):
    rows = [line.split(';') for line in data.splitlines()]
    require(all(len(r) == 4 and r[1] in {'ADC','HSI','P23','BOARD'} for r in rows), 'unsupported stimulus')
    matches = [i for i, r in enumerate(rows) if r[1:3] == ['ADC','6']]
    require(len(matches) == 1 and rows[matches[0]] == ['0','ADC','6',str(expected)], 'wrong ADC6')
    return rows[:matches[0]] + rows[matches[0]+1:]


def corr(data, code):
    rows = [r for r in csv.DictReader(io.StringIO(data), delimiter=';') if r['pc'] == r['exec']]
    times = [int(r['cycle']) for r in rows]
    require(times and all(a < b for a, b in zip(times, times[1:])), 'nonmonotone cycles')
    active = None
    touched = []
    readiness = None
    compare = None
    for r in rows:
        pc = r['pc']
        if pc == 'c74e' and readiness is None:
            compare = (int(r['d4']), int(r['r1c']) & 255, r['next'])
        elif pc == 'c757' and readiness is None:
            require(compare == (150,142,'c750'), 'wrong first D4 compare')
            readiness = int(r['cycle'])
        elif pc == 'c64c':
            require(active is None and int(r['adc6']) == code // 4 and int(r['d4']) == 150 and int(r['d0']) == 150, 'unqualified CA24 call')
            require(int(r['b7']) & 0x40 and int(r['c1']) & 0xa7 == 0x27, 'not eligible')
            active = (int(r['cycle']), int(r['r26']), None)
        elif pc == 'ca24':
            require(active is not None and active[2] is None and readiness is not None, 'unpaired CA24')
            active = (active[0], active[1], int(r['cycle']))
        elif pc == 'c689' and active is not None:
            require(active[2] is not None and readiness < active[0] < active[2], 'missing qualified CA24 entry')
            touched.append((active[2], int(r['r26'])-active[1]))
            active = None
    count, delta = CA24[code]
    require(readiness is not None and active is None and len(touched) == count and all(x[1] == delta for x in touched), 'wrong CA24 count or sign')
    return dict(d4_raw=150, first_temperature_compare_raw=142, first_temperature_ready_tick=readiness,
                ca24_count=count, first_ca24_tick=touched[0][0] if touched else None,
                per_update_delta=delta if count else None)


def verify(payload, rom):
    require(sha256(payload).hexdigest() == PIN, 'wrong archive SHA-256')
    require(len(rom) == 32768 and sha256(rom).hexdigest() == B25, 'wrong stock B25 SHA-256')
    require(rom[0xeac1-0x8000:0xeac4-0x8000] == bytes([134,121,8]), 'wrong EAC1-3 constants')
    rows = {}
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        tapes = [one_tape(z.read(ROOT+f'scenario{i}.csv').decode(), i) for i in CA24]
        require(tapes[0] == tapes[1] == tapes[2], 'ADC6 not isolated')
        for i in CA24:
            pre = ROOT + f'final/{i}-b25/'
            summary = z.read(pre+'summary.txt').decode()
            markers = ('steps=1500000','ROM_check=PASS','software_resets=0','wd=0','HSI_lost=0',
                       'collisions=0','overruns=0','UART_bytes=0')
            require(all(re.search(r'(?:^|\s)'+s+r'(?=\s|$)',summary) for s in markers)
                    and f'ca24: {CA24[i][0]}' in summary.splitlines(), 'unqualified run summary')
            rows[i] = corr(z.read(pre+'corr.csv').decode(), i)
    return dict(scope='ARCHIVED_EXACT_B25_VM_ONLY', adc6_isolated=True, rows=rows, universal_ect_onset=None,
                note='Fixed D4 and artificial sensor input; not an ECT sweep, heater or car measurement.')


def negatives(payload, rom):
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        tape = z.read(ROOT+'scenario111.csv').decode()
        t = z.read(ROOT+'final/111-b25/corr.csv').decode()
    cases = [
        lambda: verify(payload+b'!', rom), lambda: verify(payload, rom[:-1]),
        lambda: one_tape(tape.replace('0;ADC;6;111','0;ADC;6;650'),111),
        lambda: one_tape(tape+'80000000;RX;0;16\n',111),
        lambda: corr('\n'.join(x for x in t.splitlines() if ';ca24;ca24;' not in x),111),
        lambda: corr(t+'\n'+t.splitlines()[1]+'\n',111),
    ]
    for i, check in enumerate(cases):
        try:
            check()
        except ValueError:
            continue
        raise ValueError(f'negative case {i} was admitted')
    return len(cases)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('archive',type=Path)
    ap.add_argument('rom',type=Path)
    args = ap.parse_args()
    p, rom = args.archive.read_bytes(), args.rom.read_bytes()
    report = verify(p, rom)
    report['negative_rejections'] = negatives(p, rom)
    print(json.dumps(report, indent=2))
