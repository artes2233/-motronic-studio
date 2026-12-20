import sys, zipfile, hashlib, json, csv, io, pathlib
P=pathlib.Path(__file__).parent
sha=lambda b:hashlib.sha256(b).hexdigest()
BASE='8b893d260b121c824b6f90a34478e1dc9f528b44f45920643797c6a0d07ecfbf'
SOURCE='8b8112d3e0be1b17ee80d57a0ddc86fc024973d3736714bf8d5efeb5fd15eb93'
def load(path,pin):
 b=pathlib.Path(path).read_bytes();assert sha(b)==pin,'archive pin mismatch';z=zipfile.ZipFile(io.BytesIO(b));assert z.testzip() is None;return z

def build(base,source):
 a=load(base,BASE);z=load(source,SOURCE)
 member='capture/native/natural_calls.csv'; b=z.read(member);w=z.read('witness.json');receipt=z.read('capture/receipt.json');r=json.loads(receipt);d=json.loads(w)
 assert sha(b)==r['member_inventory']['natural_calls.csv']['sha256'];assert d['run_id']==r['run_id'];assert r['rom_profile']=='B25_7951_ONLY' and r['physical'] is False
 rows=list(csv.DictReader(io.StringIO(b.decode()),delimiter=';'));assert len(rows)==133
 assert [int(x['call_id']) for x in rows]==list(range(1,134))
 assert d['native']['fresh_observed_call']==rows[131]
 geometry=d['native']['geometry'];assert len(geometry['rows_cd'])==16 and len(geometry['columns_d2'])==12
 data={'schema':'motronic.f0fc.archive-tracker.v1','scope':'ARCHIVED_VM_MODEL_ONLY','run_id':r['run_id'],'rom_sha256':r['inputs_sha256']['rom'],'archive_sha256':SOURCE,'member':member,'member_sha256':sha(b),'receipt_sha256':sha(receipt),'geometry_source':'witness.json','geometry_sha256':sha(w),'geometry':geometry,'rows':rows}
 encoded=json.dumps(data,ensure_ascii=True,separators=(',',':'))
 original=a.read('START_RU.html').decode(); assert original.count('</html>')==1
 panel=(P/'panel.html').read_text();script=(P/'tracker.cjs').read_text().replace('__PINNED_DATA__',encoded);assert '</script' not in script.lower()
 addition=panel+'\n<script>\n'+script+'\n</script>\n';out=original.replace('</html>',addition+'</html>');assert out.replace(addition,'',1)==original
 return data,b,original.encode(),out.encode()
if __name__=='__main__':
 assert len(sys.argv)==4,'python build.py TEST_v2.zip M10.zip NEW_OUTPUT_DIRECTORY'
 dest=pathlib.Path(sys.argv[3]);dest.mkdir(exist_ok=False)
 data,b,old,new=build(sys.argv[1],sys.argv[2]);(dest/'START_RU.html').write_bytes(new);(dest/'natural_calls.csv').write_bytes(b);(dest/'source.json').write_text(json.dumps(data,indent=2),encoding='utf-8');print(json.dumps({'base_html_sha256':sha(old),'new_html_sha256':sha(new),'source_rows':len(data['rows']),'source_csv_sha256':sha(b),'base_zip':BASE,'source_zip':SOURCE,'unchanged_original_html_outside_insertion':True},indent=2))
