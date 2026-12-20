import csv,pathlib
p=pathlib.Path(__file__).parent
def c(path): return list(csv.DictReader(path.open(),delimiter=';'))
def events(d):
    tx=[(int(x['cycle']),0,int(x['data'],16)) for x in c(d/'client.csv') if x['event']=='TX']
    ar=c(d/'wire.csv');assert all(x['wire_result']=='OK' for x in ar)
    rx=[(int(x['start']),1,int(x['decoded'])) for x in ar]
    return [(a,b) for _,a,b in sorted(tx+rx)]
def block(data,s):
    assert data[0]==len(data) and data[-1]!=None
    return [(e,b) for val in data for e,b in [(s,val),(1-s,val^255)]]+[(s,3)]
def run(d,group):
    e=events(d)
    intro=[(1,0x55),(1,0),(1,0x81),(0,0x7e)]+block([13,1,0xf6,*b'5040021620'],1)
    assert e[:len(intro)]==intro
    i=len(intro)
    for j,r in enumerate(c(d/'snapshot_read.csv')):
        cmd,seq,typ=(int(r[k],16) for k in ('command','seq','reply'))
        payload=[int(x,16) for x in r['data_hex'].split()]
        assert seq==3+2*j
        if cmd==8: req=[4,seq-1,cmd,0];assert typ==0xfb and len(payload)==2
        else:
            addr=int(r['address'],16) if cmd==3 else (0xcd if j%5<2 else 0xd2)
            n=6 if group and j%5<2 else 2
            req=[6,seq-1,cmd,n,addr>>8,addr&255];assert len(payload)==n and typ==(0xfe if cmd==1 else 0xfd)
        match=block(req,0)+block([3+len(payload),seq,typ,*payload],1)
        assert e[i:i+len(match)]==match,(d,j)
        print(d.parts[-2:],j,cmd,len(payload),len(match))
        i+=len(match)
    assert i==len(e)
for r in ('b20','b25','cfaf'):
    run(p/'native'/r,True)
    run(p/'archive'/r,False)
    proof=[line.split(',') for line in (p/'native'/r/'proof.csv').read_text().splitlines()]
    offset=0
    for row in c(p/'native'/r/'snapshot_read.csv'):
        if row['command']=='8': continue
        data=[int(x,16) for x in row['data_hex'].split()];n=len(data)
        blockrows=proof[offset:offset+n]; offset+=n
        assert [int(a[-1],16) for a in blockrows]==data
        assert [int(a[-2],16) for a in blockrows]==list(range(0xcd if n==6 else 0xd2, (0xcd if n==6 else 0xd2)+n))
        assert {a[2] for a in blockrows}=={'2c5a' if row['command']=='1' else '2d5a'}
    assert offset==len(proof)
for rate in (9600,9375):
    for name,n,k in [('pair',24,1),('ADC',20,1),('group6',32,1),('DIOLUM_3',68,3),('group6_ADC',52,2)]:
        for gap in (0,.5,1):
            t=10*n*1000/rate+n*gap # recurring pair/frame turnaround, incl cycle boundary
            print(rate,name,n, k,gap,round(t,4),round(1000/t,4))
