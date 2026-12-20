import re,json,collections
from pathlib import Path
p=Path(__file__).resolve().parent
a,b=(p/'e28d2a81.md').read_text().split('## MS40.1 s199 — мастер-таблица')
r0=re.findall(r'^\| (0x[0-9A-F]+) \| (\d+) \| (\d+) \| (0x[0-9A-F]+) \| (\S+) \| (да|нет) \|',a,re.M)
r1=re.findall(r'^\| (0x[0-9A-F]+) \| (\d+) \| (0x[0-9A-F]+) \| (\S+) \| (да|нет) \|',b,re.M)
by=collections.defaultdict(dict)
for g,s,a,z,ok in r1:by[g][int(s)]=(a,z,ok)
pairs=[(i+13,i,by['0xDD36'][i][0]) for i in range(23)]
assert all(by['0xDD1C'][a]==by['0xDD36'][b] for a,b,_ in pairs)
code=(p/'98e7fe36.md').read_text()
data=(p/'41565c0a.md').read_text()
assert all(t in code for t in ['0x2BC2','0x2FA7','0x2FAF','0x02EE','0x2DC2'])
assert all(t in data for t in ['0x2BC4','255 слов','0x2DC2'])
assert (0x2dc2-0x2bc2)//2==256 and (0x2dc2-0x2bc4)//2==255
asm=(p/'f88adbdb.md').read_text()
assert 'and R54, #003E' in asm and 'and R56,#3E' in asm and '#0002' in asm
span=max((x+2)&0x3e for x in range(0,64,2))+2
assert (span,span//2)==(64,32)
assembly=(p/'215cfe60.md').read_text()
readiness=(p/'6dc2b7a7.md').read_text()
assert '(GP25)' in readiness and 'GP23–GP25 на этой плате не выведены' in assembly
assert 'PIO ловит' in assembly and 'PIO (в прошивке пока нет' in readiness
res={'MS40_document_rows':{'MS40.0':len(r0),'MS40.1':len(r1),'recognized_ms40_0':sum(r[-1]=='да' for r in r0),'recognized_ms40_1':sum(r[-1]=='да' for r in r1)},'duplicates_across_DD1C_DD36':pairs,'queue_mask_implied_slots':span//2,'note_reported_capacity':16,'hardware_conflicts':['GP25 requirement vs unavailable pin','planned PIO vs unimplemented']}
(p/'report.json').write_text(json.dumps(res,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(res,ensure_ascii=False))
