"""Optional provenance audit. No source execution or extraction from ZIP."""
from pathlib import Path
from hashlib import sha256
import sys,zipfile,json
d=Path(sys.argv[1])
root=Path(__file__).resolve().parents[1]
pins={
'Motronic_Studio_Host_Plant_Load_IAT_Source_v1.zip':'43c40ea63e7b6882619038d08d82ca0c8d60fe57b606193f86dc509a653e579a',
'Motronic_Studio_Stock_B25_Warm_ABA_RPM_Pedal_Source_v1.zip':'b934580c35a636a925f6fcec501577702b292c6783ad3871c2ec7fceb82c664e',
'P02_ENGINE_INTERFACE_01.zip':'adb4e536e22f56fb09d58120518690ae4e828d7779c36aa9253ab7e32bfce6e3',
'Motronic_CPU_0BD_Clock_01.zip':'cc142bd63db123a79a9f99b943928b2076c50c81e5dfd63180ee21022d9a2fd0'}
for name,h in pins.items():
    p=d/name
    assert sha256(p.read_bytes()).hexdigest()==h
    with zipfile.ZipFile(p) as z:
        assert z.testzip() is None
        count=0
        if 'SHA256SUMS.txt' in z.namelist():
            for line in z.read('SHA256SUMS.txt').decode().splitlines():
                digest,member=line.split(None,1)
                assert sha256(z.read(member.strip().lstrip('*'))).hexdigest()==digest
                count+=1
        print(name,h,'CRC',len(z.namelist()),'manifest',count)
        if 'Host_Plant' in name:
            for f in ('run_plant.py','plant_core.py','engine_physics.py','normal_dme31.json'):
                assert z.read(f)==(root/'model'/f).read_bytes()
                print(f,sha256(z.read(f)).hexdigest())
        if 'Warm_ABA' in name:
            for f in ('aba_host_port.py','aba_gate.py'):
                print(f,sha256(z.read(f)).hexdigest())
                for i,l in enumerate(z.read(f).decode().splitlines(),1):
                    if 'c["load_percent"]==0' in l or 'ONLY_PREREGISTERED' in l or 'NATIVE_IAT_RAW10=' in l:
                        print(i,l.strip())
