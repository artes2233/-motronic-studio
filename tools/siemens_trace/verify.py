"""Offline reproduction. Only the input manifest supplies accepted ROM hashes."""
import argparse
import csv
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
CORE = HERE.parent / 'worker12/openc166'
COLUMNS = ('family mode pins stop addr_hex pc_hex addrsel2_hex steps cycles flash_bytes '
           'mirrored_bytes addat2_reset_reads adc_selected_mask final_addat addat_reads '
           'adc_read_mask last_sample local_unique local_writes local_reads cs2_unique '
           'cs2_writes cs2_reads window_unique window_writes window_reads ssc_tx p6_latch '
           'cs3_count cs3_addr_width_value_hex').split()


def check(ok, label):
    if not ok:
        raise ValueError(label)


def build(tmp, sanitize):
    options = ['g++', '-std=c++20', '-O1', '-I', str(CORE)]
    if sanitize:
        options += ['-fsanitize=undefined', '-fno-sanitize-recover=all']
    sources = [CORE / s for s in ('disasm.cpp', 'isa/isa.cpp', 'sim/cpu.cpp',
                                   'sim/machine.cpp', 'sim/peripherals.cpp')]
    exe = tmp / 'trace.exe'
    subprocess.run(options + [HERE / 'main.cpp', *sources, '-o', exe], check=True)
    return exe


def validate(family, rows):
    expected = {
        'MS41': {'strict': ('CAN41_WRITE', 'd080'), 'ram8': ('WINDOW41_UNWRITTEN', 'd087'),
                 'cold00': ('CAN41_WRITE', 'd010'), 'coldFF': ('CAN41_WRITE', 'd010')},
        'MS42': {'strict': ('UNMODELED_WRITE', '10000'), 'ports': ('UNMODELED_WRITE', 'c000'),
                 'memory': ('CAN_WRITE', 'ef17'), 'ram8': ('SSC_REPLY_REQUIRED', 'f0b2')},
        'MS43': {'strict': ('UNMODELED_WRITE', '80000'), 'ports': ('ROM_RANGE', 'efff0'),
                 'memory': ('CAN_WRITE', 'ef1f'), 'ram8': ('ADC_INPUT_REQUIRED', 'ffa0'),
                 'ram16': ('CS2_RANGE', '50000')},
    }[family]
    if family == 'MS43':
        for mode in ('adcLow', 'adcHigh', 'adcRamp'):
            expected[mode] = ('XRAM_UNWRITTEN', None)
    required = {(mode, pins) for mode in expected for pins in (0, 65535)}
    if family == 'MS41':
        required.update(('cold00', 1 << bit) for bit in range(16))
    keyed = {(r['mode'], int(r['pins'])): r for r in rows}
    check(set(keyed) == required and len(rows) == len(required), 'incomplete or duplicate cases')
    for (mode, pins), row in keyed.items():
        stop, addr = expected[mode]
        check(row['family'] == family and row['stop'] == stop, row)
        check(row['addr_hex'] in ([addr] if addr else ['e7ea', 'e7ec']), row)
        check(int(row['steps']) > 0 and int(row['flash_bytes']) > 0, row)
        events = row['cs3_addr_width_value_hex'].split()
        check(len(events) == int(row['cs3_count']), row)
        if mode == 'strict' or family == 'MS41':
            check(not events, row)
        elif family == 'MS42':
            check(events[0] == '10000/1/f8', row)
        else:
            check(events[0] == '80000/2/78', row)
        if mode == 'strict' and family != 'MS41':
            check(int(row['steps']) == (28 if family == 'MS42' else 39), row)
        if family == 'MS41' and mode == 'cold00':
            base = keyed[mode, 0]['steps']
            check((row['steps'] != base) == bool(pins & 4096), row)
        if family == 'MS42' and mode == 'ram8':
            check(row['ssc_tx'] == '34710' and row['cs3_count'] == '4', row)
        if family == 'MS43' and mode.startswith('adc'):
            check(row['adc_read_mask'] == '65535' and row['adc_selected_mask'] == '65535', row)
            check(int(row['last_sample']) == {'adcLow': 128, 'adcHigh': 896, 'adcRamp': 284}[mode], row)
            check(row['cs2_unique'] == '8192' and int(row['mirrored_bytes']) > 0, row)


def run(exe, source, entry, tmp):
    digest = entry['sha256']
    check(sha256(source.read_bytes()).hexdigest() == digest, f'input SHA: {source}')
    # Fixed ASCII basename also works with Windows CRT and non-ASCII archive paths.
    local = tmp / 'input.bin'
    shutil.copyfile(source, local)
    check(sha256(local.read_bytes()).hexdigest() == digest, 'copy changed')
    output = subprocess.check_output([exe, entry['family'], local.name], cwd=tmp,
                                     text=True, timeout=90)
    check(sha256(local.read_bytes()).hexdigest() == digest, 'input changed')
    check(sha256(source.read_bytes()).hexdigest() == digest, 'source changed')
    rows = list(csv.DictReader(output.splitlines(), fieldnames=COLUMNS))
    validate(entry['family'], rows)
    print(entry['family'], entry['sw'], digest[:12], len(rows), 'pairs PASS', flush=True)
    return [dict(sha12=digest[:12], sw=entry['sw'], **r) for r in rows]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('archive', type=Path)
    ap.add_argument('alpina', type=Path)
    ap.add_argument('output', type=Path)
    ap.add_argument('--sanitize', action='store_true')
    ap.add_argument('--exe', type=Path, help='use an existing test build')
    args = ap.parse_args()
    with (HERE / 'inputs.csv').open(encoding='utf8') as stream:
        entries = list(csv.DictReader(stream))
    check(len(entries) == len({r['sha256'] for r in entries}) == 15, 'input manifest')
    sources = [getattr(args, r['source']) / r['path'] for r in entries]
    check(not args.output.exists(), 'choose a new output path')
    result = []
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        exe = args.exe.resolve() if args.exe else build(tmp, args.sanitize)
        for family, size in [('MS41', 262144), ('MS42', 524288), ('MS43', 524288)]:
            for length, value in [(size//2, 1), (size, 255), (size, 0)]:
                (tmp / 'invalid.bin').write_bytes(bytes([value])*length)
                ret = subprocess.run([exe, family, 'invalid.bin'], cwd=tmp, capture_output=True, timeout=10)
                check(ret.returncode == 1 and not ret.stdout, 'invalid input accepted')
        for entry, source in zip(entries, sources):
            result.extend(run(exe, source, entry, tmp))
    check(len(result) == 208, 'incomplete matrix')
    with args.output.open('x', encoding='utf8', newline='') as stream:
        w = csv.DictWriter(stream, ['sha12', 'sw', *COLUMNS], lineterminator='\n')
        w.writeheader()
        w.writerows(result)
    print('PASS 416 cold executions, 9 invalid inputs rejected. ENGINE_NOT_RUN')


if __name__ == '__main__':
    main()
