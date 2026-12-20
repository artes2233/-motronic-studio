import csv, re, sys
from pathlib import Path
p=Path(sys.argv[1] if len(sys.argv)>1 else Path(__file__).parent/'verified')
steps=0
for n in ('b20','b25','cfaf','b20_high'):
    d=p/n
    lifecycle=list(csv.DictReader((d/'lifecycle.csv').open(),delimiter=';'))
    replies=list(csv.DictReader((d/'snapshot_read.csv').open(),delimiter=';'))
    summary=(d/'summary.txt').read_text()
    assert "software_resets=0" in summary and 'wd=0' in summary and 'ROM_check=PASS' in summary
    assert 'collisions=0' in summary and 'overruns=0' in summary
    steps+=int(re.search(r'steps=(\d+)',summary)[1])
    events=[r['event'] for r in lifecycle]
    term=[r for r in lifecycle if r['event']=='closed']
    assert len(term)==1 and term[0]['pc']=='26b0' and term[0]['state']=='40'
    assert 'generation_2' in events
    assert [int(r['seq'],16) for r in replies[:2]]==[3,5]
    assert [int(r['param'],16) for r in replies[:2]]==[0,6]
    assert all(int(r['command'],16)==8 for r in replies)
    # Original, actual host-to-ECU bytes before second generation. Last four TX are CMD06.
    tx=[int(r['data'],16) for r in csv.DictReader((d/'client.csv').open(),delimiter=';') if r['event']=='TX' and int(r['cycle'])<int(term[0]['cycle'])]
    assert tx[-4:]==[3,6,6,3],tx[-4:]
    if n.endswith('_high'):
        assert 'status=limit' in summary
        assert len(replies)==2 and 'wake_accepted' not in events
        gate=[r for r in lifecycle if r['event']=='wake_RCD_gate']
        assert gate and all(r['pc']=='2fa1' and int(r['cd'],16)>=int(r['threshold'],16)==50 for r in gate)
        print(n, f'CD gate blocked {len(gate)} times without a CPU reset')
        continue
    assert 'status=client_done' in summary
    assert len(replies)==4
    assert [int(r['seq'],16) for r in replies[2:]]==[3,5]
    assert [int(r['param'],16) for r in replies[2:]]==[0,6]
    assert [(bytes.fromhex(''.join(f'{int(v,16):02x}' for v in r['data_hex'].split()))) for r in replies]==[b'\x00\x00',b'\x03\x09',b'\x00\x6f',b'\x03\x09']
    wake=[r for r in lifecycle if r['event']=='wake_accepted']
    assert len(wake)==1 and wake[0]['pc']=='3048' and int(wake[0]['cd'],16)==33 and int(wake[0]['threshold'],16)==50
    late=[r for r in lifecycle if r['event']=='old_generation_byte_dropped']
    assert len(late)==6 and all(r['generation']=='2' for r in late)
    print(n, '2 native sessions / fresh ADC0 / repeated SEQ pairs / 6 deferred old bytes dropped')
print('PASS:', steps, 'native main-loop instructions across positive and bounded negative runs')
