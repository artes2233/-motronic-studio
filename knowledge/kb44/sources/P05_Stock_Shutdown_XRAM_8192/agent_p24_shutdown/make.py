
from pathlib import Path
import hashlib, sys
p=Path('agent_ramusage/core58.inc')
raw=p.read_bytes()
assert hashlib.sha256(raw).hexdigest()=='8413d30b6860e15406bb5d377c3231e6b26c85d78345c02ed4d6c235b639f021'
s=raw.decode()
a='int external_p23=-1;'
b=' if(a==0x10 && wsr==0 && external_p23>=0) return (mem[a]&~8)|(external_p23?8:0);'
assert s.count(a)==s.count(b)==1
s=s.replace(a,'int external_p23=-1, external_p24=-1;')
s=s.replace(b,' if(a==0x10 && wsr==0 && (external_p23>=0 || external_p24>=0)){u8 v=mem[a]; if(external_p23>=0)v=(v&~8)|(external_p23?8:0); if(external_p24>=0)v=(v&~16)|(external_p24?16:0); return v;}')
sys.stdout.write(s)

