"""Offline 6500-rpm smoke against the real VM worker; supply a private runtime folder."""
import argparse
import hashlib
import pathlib
import subprocess

p = argparse.ArgumentParser()
p.add_argument('worker', type=pathlib.Path)
p.add_argument('runtime', type=pathlib.Path)
args = p.parse_args()
worker = args.worker.resolve(strict=True)
runtime = args.runtime.resolve(strict=True)
pins = {
    '7951.bin': '57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
    'mask.bin': '5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
    'stand_zero.boot.csv': '416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83',
}
assert all(hashlib.sha256((runtime/name).read_bytes()).hexdigest() == sha for name, sha in pins.items())
rpm = [0]*48 + [160]*30 + [270]*60 + [800]*60
for plateau in range(900, 6500, 100):
    rpm += [plateau]*3
rpm += [6500]*110
inputs = ''.join(f'1 {n*1000} 126 0 811 360 728 169\n' for n in rpm) + '0 0 0 0 0 0 0 0\n'
r = subprocess.run([str(worker), 'stand_zero.boot.csv'], cwd=runtime,
                   input=inputs, text=True, capture_output=True, timeout=150)
assert r.returncode == 0 and 'VM_FAULT' not in r.stderr, (r.returncode, r.stderr)
lines = r.stdout.splitlines()
frames = [s.split() for s in lines if s.startswith('S ')]
assert len(frames) == len(rpm) and lines[-1].split() == ['OFF', str(len(rpm)), frames[-1][3]]
for i, (row, n) in enumerate(zip(frames, rpm)):
    assert int(row[1]) == i and int(row[5]) == n*1000
    assert (i+1)*480000 <= int(row[3]) < (i+1)*480000 + 200
steady = [int(x[7])*40 for x in frames[-80:]]
assert all(abs(n-6500) <= 40 for n in steady), steady
print('PASS', len(rpm), 'frames, raw CD RPM', sorted(set(steady)), 'normal OFF')
