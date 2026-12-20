import csv, pathlib as P, json, hashlib, collections, sqlite3
h=lambda b:hashlib.sha256(b).hexdigest()
base=P.Path('../kb18_inputs/Motronic_405_KB17_Reset_Online.sqlite')
assert h(base.read_bytes())=='73e903b9f635141875d0e14b904b0f913037d8c86ec18b84d258fd448d39721c'
c=sqlite3.connect(base.as_uri()+'?mode=ro' if base.is_absolute() else 'file:'+str(base)+'?mode=ro',uri=True)
rom={i:b for i,b in c.execute('select id,content from sources where id in (14,15)')}
checks=0
for r in csv.DictReader(open('fuel09/pc_evidence.csv')):
 a=int(r['PC'],16)-0x8000; n=int(r['length'])
 for i,k in [(14,'AT_B20_hex'),(15,'AT_B25_hex')]:
  assert rom[i][a:a+n]==bytes.fromhex(r[k]),(i,r['PC']);checks+=1
m=json.load(open('fuel09/provenance.json'));assert all(h(P.Path('fuel09',n).read_bytes())==v for n,v in m['evidence_member_sha256'].items())
report={'fuel09_exact_pc_byte_checks':checks,'fuel09_manifest_members':len(m['evidence_member_sha256']),'rom_sha256':{str(i):h(b) for i,b in rom.items()},'runs':{}}
for n in ['b20','b25']:
 p=P.Path('final_'+n); d=P.Path('dot35')/n
 matches={x:h((p/x).read_bytes()) for x in ['summary.txt','coverage.csv','exchange.csv'] if (p/x).read_bytes()==(d/x).read_bytes()};assert len(matches)==3
 r=list(csv.DictReader((p/'accumulator_runtime.csv').open(),delimiter=';')); assert all(x['status']=='PASS' for x in r)
 cv={int(x['pc_hex'],16):int(x['executions']) for x in csv.DictReader((p/'coverage.csv').open(),delimiter=';')};assert cv[0xe518]==cv[0xe594]==len(r)
 frames=list(csv.DictReader((p/'exchange.csv').open(),delimiter=';'));f=[x for x in frames if x['length']=='5'];assert all(int(x['word_le_raw'])==int(x['ram44d8'])==int.from_bytes(bytes.fromhex(x['data_hex'])[3:5],'little') for x in f)
 normal=[int(x['low3']) for x in f if int(x['command_hex'],16)<=5]; assert all((a+1)%6==b for a,b in zip(normal,normal[1:]))
 ds=list(csv.DictReader((p/'deferred_pc.csv').open(),delimiter=';'));assert all(x['requested_pc']=='e518' and x['executed_pc']=='8014' and x['irq_requested_before']=='1' for x in ds)
 report['runs'][n]={'pass':len(r),'release':sum(int(x['release']) for x in r),'skip':sum(bool(int(x['B6'])&8) for x in r),'cap_applied':sum(int(x['increment'])<int(x['r42']) and not int(x['B6'])&8 for x in r),'raw4472':sorted(set(int(x['raw4472']) for x in r)),'irq_deferrals':len(ds),'frames5':len(f),'normal_command_transitions':len(normal)-1,'identical_archived_outputs':matches,'coverage':{f'{k:04X}':cv.get(k,0) for k in [0xe518,0xe51e,0xe53d,0xe54d,0xe554,0xe55d,0xe56f,0xe594,0xe16e,0xbd7e]}}
print(json.dumps(report,indent=2));P.Path('audit.json').write_text(json.dumps(report,indent=2))
