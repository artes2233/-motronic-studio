import csv,collections,json
from pathlib import Path
p=Path(__file__).resolve().parent
r=list(csv.DictReader((p/'c968.csv').open(),delimiter=';'))
num=lambda x,k:int(x[k]); signed=lambda v:(v+32768)%65536-32768
s=(p/'summary.txt').read_text()
for x in ['steps=140000000','ROM_check=PASS','software_resets=0','wd=0','HSI_lost=0','collisions=0','aborted=0','early=0','bad_sync=0']:assert x in s,x
c=collections.Counter(a['pc'] for a in r)
assert c['c93e']==250 and c['c968']==1
ad=[a for a in r if a['pc']=='c93e']; reset=next(a for a in r if a['pc']=='c968'); idx=r.index(reset)
for i,a in enumerate(ad):
 assert num(a,'prev4534')==250-i and num(a,'4534')==249-i
 assert not num(a,'r23')&1 and num(a,'b7')&64 and num(a,'46ce')>100
 assert 70<=2*(num(a,'adc6')//2)<=126
 assert signed(num(a,'4114'))==-1024
assert signed(num(reset,'prev4114'))==-1024 and num(reset,'4114')==0
assert num(reset,'4112')==num(ad[-1],'4112')==34304
assert num(reset,'4116')==num(reset,'4118')==num(reset,'411a')==0
last=next(a for a in reversed(r[:idx]) if a['pc']=='e40b');first=next(a for a in r[idx+1:] if a['pc']=='e40b')
assert num(last,'44e2')==63579 and num(first,'44e2')==32815 and num(first,'4534')==250
assert num(first,'4114')==0 and num(first,'4112')==34304
assert all(num(a,'4114')==0 for a in r[idx:] if a['pc']=='e40b')
# The C922 entries from first admitted decrement up to clear are consecutive admitted passes.
gates=[a for a in r if a['pc']=='c922' and num(ad[0],'cycle')-1000<=num(a,'cycle')<=num(reset,'cycle')]
assert len(gates)==251 and all(not num(a,'r23')&1 and num(a,'b7')&64 and num(a,'46ce')>100 for a in gates)
print(json.dumps({'status':'VERIFIED_VM','counts':dict(c),'gates':len(gates),'reset_cycle':num(reset,'cycle'),'first_decrement_cycle':num(ad[0],'cycle'),'last_decrement_cycle':num(ad[-1],'cycle'),'preserved_4112':signed(num(reset,'4112')),'first_factor_after_reset_cycle':num(first,'cycle'),'factor_before':num(last,'44e2'),'factor_after':num(first,'44e2')},indent=2))
