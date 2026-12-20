from pathlib import Path
import json
p=Path
d=json.loads(p('evidence/run30.json').read_text())
assert len(d['rows'])==120 and sum(x[13]==0 for x in d['rows'])==80
html=p('replay.tpl').read_text(encoding='utf8').replace('DATA_HERE',json.dumps(d)).replace('CSV_HERE',json.dumps(p('evidence/diagnostic30.csv').read_bytes().decode()))
p('Motronic_405_DME31_30s.html').write_text(html,encoding='utf8')
