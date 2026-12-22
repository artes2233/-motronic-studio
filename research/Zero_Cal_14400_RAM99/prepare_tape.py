"""Prepare the published 433-window sensor tape from the exact private NTC profile."""
import argparse, json
from pathlib import Path
from offline_matrix import raw, NTC_SHA, STAGES

def out(profile):
    ntc=json.loads(raw(profile,NTC_SHA))['ntc']
    nearest=lambda t:min(range(1024),key=lambda i:abs(ntc[i]-t))
    air,ect=nearest(20),nearest(82)
    return ''.join(f'1 {rpm*1000} {maf} {tps} 811 360 {air} {ect}\n'*n for n,rpm,tps,maf in STAGES)+'0 0 0 0 0 0 0 0\n'
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('profile',type=Path);a=p.parse_args()
    print(out(a.profile),end='')
