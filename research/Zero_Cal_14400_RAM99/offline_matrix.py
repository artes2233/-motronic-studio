"""Pinned schema and input helpers for the RAM-only virtual suite."""
from pathlib import Path
from hashlib import sha256
import csv
import json

STOCK_SHA='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
CAT_SHA='3185a6364ebb5941d2ae5a17fb7cb4eddaf8e4c9b7efa39b3137ec2002458ea6'
MASK_SHA='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'
BOOT_SHA='416c503e269afee9b76a0995add82b8be6dce378fbaf6ba2fc8c5375ad69eb83'
NTC_SHA='fdfaf316ae5ef8a31e0e59ce77fb63403aed41e9385a45f83698edb91124cf60'
# Reset-sensitive voltages and arbitrary unauthorized command traffic are excluded.
STAGES=[(48,0,100,126),(30,160,100,126),(60,270,100,126),
        (55,840,100,126),(40,1300,175,230),(45,1800,315,520),
        (40,2600,430,630),(40,3400,960,825),(30,2700,100,300),
        (45,840,100,126)]

def need(ok,why):
    if not ok: raise ValueError(why)
def h(b): return sha256(b).hexdigest()
def raw(p,checksum):
    b=p.read_bytes();need(h(b)==checksum,'hash: '+p.name);return b
def get_catalog(path,stock):
    rows=[]
    for r in csv.DictReader(raw(path,CAT_SHA).decode('utf-8-sig').splitlines(),delimiter=';'):
        i,a,b,w=(int(r['ID']),int(r['Начало_CPU'],16),int(r['Конец_CPU_не_включая'],16),int(r['Байт_на_ячейку']))
        nx,ny=int(r['Строки']),int(r['Столбцы'])
        need(1<=i<=99 and 0xeefc<=a<b<=0xf8ce and w in (1,2) and b-a==w*nx*ny,'bad catalog geometry')
        need(h(stock[a-0x8000:b-0x8000])==r['SHA256_тела'],'catalog data mismatch')
        rows.append((i,a,b,w))
    rows.sort()
    need([q[0] for q in rows]==list(range(1,100)),'incomplete 99')
    owned=set()
    for i,a,b,w in rows:
        need(not owned.intersection(range(a,b)),'overlap');
        owned.update(range(a,b))
    return rows

