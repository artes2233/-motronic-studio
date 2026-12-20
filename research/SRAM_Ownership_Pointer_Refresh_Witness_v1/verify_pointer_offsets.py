"""Independent byte-offset verifier for the core archived pointer witness."""
from pathlib import Path
import argparse,bisect,collections,csv,hashlib,json,struct,zipfile

def read_csv(p):
    with p.open(newline="",encoding="utf-8") as f:return list(csv.DictReader(f))
def must(b,m):
    if not b:raise ValueError(m)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cpu53",required=True,type=Path)
    p.add_argument("--observations",type=Path,default=Path(__file__).resolve().parent/"observations")
    a=p.parse_args()
    archive=a.cpu53.read_bytes()
    def sha(b):return hashlib.sha256(b).hexdigest()
    must(sha(archive)=="118ddb31e46d7c88fab9584283bd88c665482cec3a372de1edb40f6f8999fb05","CPU53 archive pin")
    with zipfile.ZipFile(a.cpu53) as z:b=z.read("boot/watch/ram_access.bin")
    must(sha(b)=="81ee00639e068014aa18ad13aa0fe6988041b6bbc69494f1dd752ddec0b5c620","CPU53 native member pin")
    rec=struct.Struct("<QIHHHBBBBBB")
    rows=list(rec.iter_unpack(b))
    origin=collections.defaultdict(list)
    openid=0;store_epoch={};finish={};inside=[]
    storepcs={0x2f6b,0x2f74,0x2f79,0x2f7d,0x2f85,0x2f8e,0x2f91,0x2f95}
    for k,r in enumerate(rows):
        pc,a0,wr=r[2],r[4],r[8]
        if wr:
            origin[a0].append(k)
            if pc in storepcs:
                if pc==0x2f6b:
                    must(openid==0,"nested loader refresh")
                    openid=len(finish)+1
                must(openid>0,"store out of refresh")
                store_epoch[k]=openid
                if pc==0x2f95:
                    finish[openid]=k
                    openid=0
        elif openid and a0 in (0x68,0x6a,0x6c,0x6e):
            must(k+1<len(rows) and rows[k+1][:3]==r[:3] and rows[k+1][4]==a0+1 and r[5]==2,
                 "archived native pair")
            inside.append((openid,k,a0))
    p0=read_csv(a.observations/"in_flight_word_reads.csv")
    must(len(finish)==384 and [(int(q["pass"]),int(q["record_low"]),int(q["reg"],16)) for q in p0]==inside,
         "all 30/384 in-flight rows directly indexed")
    count=collections.Counter()
    for q,(generation,k,a0) in zip(p0,inside):
        r=rows[k];high=rows[k+1]
        raw=r[-1]+256*high[-1]
        must(raw==int(q["raw_word"],16) and r[0]==int(q["tick"]) and r[2]==int(q["pc"],16)
             and k+1==int(q["record_high"]),"word read content")
        pair=[]
        for b0,role in ((a0,"low"),(a0+1,"high")):
            prior=origin[b0][bisect.bisect_left(origin[b0],k)-1]
            prev=rows[prior]
            ep=store_epoch[prior]
            must(prior==int(q[role+"_record"]) and prev[0]==int(q[role+"_tick"])
                 and prev[2]==int(q[role+"_pc"],16) and ep==int(q[role+"_pass"]),
                 "independent last-store row and pass")
            pair.append("C" if ep==generation else "P")
        must("".join(pair)==q["class_cp_low_high"],"same-value previous/current classification")
        count["".join(pair)]+=1
    must(count=={"CC":21,"PC":5,"PP":4},"class counts")
    m=read_csv(a.observations/"b25_phase_ownership.csv")
    must([int(r["address"],16) for r in m]==list(range(0x4000,0x6000))
         and sum(int(r["sim_factory_byte_read"]) for r in m)==8121
         and [r["address"] for r in m if r["sim_factory_byte_read"]=="0"]==
             [f"{k:04X}" for k in range(0x4672,0x46b9)]
         and all(r["qualified_free"]=="False" for r in m),"address map completeness, unknown hole, no writable claim")
    w=json.loads((a.observations/"witness.json").read_bytes())
    must(sum(w["qualified_writes_by_observed_phase"].values())==6660167
         and sum(int(r["diag_vm_w_"+n]) for r in m for n in w["diag_phase_labels"])==6660167,
         "consistent archived aggregate")
    print("PASS exact CPU53 offsets + independent bisect last-store lineage for all 30 reads")
    print("PASS phase table and archived aggregate consistency; raw diagnostic stream verification is audit_sram.py")
    print("NO VM/contact/firmware")
if __name__=="__main__":main()

