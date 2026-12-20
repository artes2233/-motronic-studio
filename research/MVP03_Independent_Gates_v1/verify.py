#!/usr/bin/env python3
"""Read-only, no dependencies. Checks this exact archival evidence, not freshness."""
import argparse, collections, csv, hashlib, io, json, pathlib, struct, zipfile

HERE = pathlib.Path(__file__).resolve().parent
ROM = {
    'b25': '57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822',
    'b20': 'e211d46693c03002f74ff6abf4e817d5052e3d758e60141bd312881912644c44',
    'cfaf': '7eba438b820cc14dc31d2b2c44b36c021353f3b859ebb3239bb928cafa862f35',
    'mask': '5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8',
}
NATIVE = '1720338d44a22ca6d3a4be1c97b276396f41001020621196c1f6e24d9a955470'
DOT54 = '94d8a6be2d467e1532baa1dd4b8e2bebef7a722b7ef442869b5279c8c1fc3899'
DIRECTORY = 'bfd805091188b73469c9551f6945b184477bfd3277e813b02b26d16ae6216807'
def need(ok, why):
    if not ok:
        raise ValueError(why)
def sha(data):
    return hashlib.sha256(data).hexdigest()
def pinned(path, digest):
    data = path.read_bytes()
    need(sha(data) == digest, 'SHA256: ' + path.name)
    return data
def rows(data, sep=';'):
    return list(csv.DictReader(io.StringIO(data.decode('ascii')), delimiter=sep))
def archive(path, pin, members, pins):
    with zipfile.ZipFile(io.BytesIO(pinned(path, pin))) as z:
        for name in members:
            need(z.namelist().count(name) == 1 and sha(z.read(name)) == pins[name], name)

def main():
    parser = argparse.ArgumentParser()
    for key in [*ROM, 'native', 'dot54']:
        parser.add_argument('--'+key, type=pathlib.Path)
    args = vars(parser.parse_args())
    pins = json.loads((HERE/'pins.json').read_text('utf-8'))
    data = {k: pinned(HERE/'fixture'/pathlib.Path(k).name, v) for k,v in pins['fixture'].items()}
    result = {'scope':'HOST_ARCHIVE_ONLY','fresh_run':False, 'physical':False}
    if args['native']:
        archive(args['native'], NATIVE, [k for k in pins['fixture'] if k.startswith('observed/')]+list(pins['patched']), {**pins['fixture'], **pins['patched']})
        result['native_zip']='MATCH'
    if args['dot54']:
        archive(args['dot54'], DOT54, ['coord54/b25.extra.csv'], pins['fixture'])
        result['dot54_zip']='MATCH'
    directory = rows(data['directory.csv'], ',')
    need(len(directory)==99, 'directory length')
    for i,r in enumerate(directory,1):
        need(int(r['id'])==i and int(r['header_cpu'],16)<int(r['body_cpu'],16),'directory row')
    for profile in ['b25','b20','cfaf']:
        if args[profile]:
            blob=pinned(args[profile], ROM[profile])
            need(len(blob)==32768 and sha(blob[0x78ce:0x7998])==DIRECTORY,'profile / directory')
            pointers=struct.unpack_from('<101H',blob,0x78ce)
            need(pointers==(0xf8ce, *(int(x['header_cpu'],16) for x in directory),0xfe0f),'pointers')
            for i,row in enumerate(directory,1):
                h=pointers[i]-0x8000
                b=int(row['body_cpu'],16)-0x8000
                end=(pointers[i+1] if i<99 else 0xf8ce)-0x8000
                cursor, cells=h,1
                while cursor<b:
                    n=blob[cursor+1]
                    need(n>0,'empty axis')
                    cells*=n
                    cursor+=2+n
                need(cursor==b and b+cells==end, 'extent '+str(i))
                need((sha(blob[h:b]),sha(blob[b:end]))==(row[profile+'_axis'],row[profile+'_body']),'map SHA '+str(i))
            result[profile]='99/99 extents and byte hashes'
    if args['mask']:
        need(len(pinned(args['mask'],ROM['mask']))==8192,'mask length')
        result['mask']='MATCH'
    for profile in ['b20','cfaf']:
        split=collections.defaultdict(list)
        for row in directory:
            k=[kind for kind in ['axis','body'] if row[profile+'_'+kind]!=row['b25_'+kind]]
            split['+'.join(k) or 'same'].append(int(row['id']))
        result[profile+'_vs_b25']={k:len(v) for k,v in sorted(split.items())}
        need(result[profile+'_vs_b25']==({'axis':1,'axis+body':77,'body':6,'same':15} if profile=='b20' else {'axis+body':1,'body':4,'same':94}),'split')
    oracle={int(r['axis_raw']):int(r['actual_q8']) for r in rows(data['coord54/b25.extra.csv'],',') if r['table']=='f8c4'}
    need(set(oracle)==set(range(256)),'oracle domain')
    maps=rows(data['observed/maps.csv'])
    reads=[r for r in maps if r['kind']=='table_read_f8c4']
    stores=[r for r in maps if r['kind']=='filter_store_4528']
    need(len(reads)==len(stores)==247,'archived map counts')
    need(all(r['pc']=='935e' and oracle[int(r['axis_c9'])]==int(r['result_q8_8']) for r in reads),'map comparison')
    need(all(r['result_q8_8']!=r['consumer_before_or_after'] for r in stores),'store differs in this fixture')
    result['map_oracle_matches']=len(reads)
    result['store_fields_differ']=len(stores)
    result['C9_at_Q13568']=dict(collections.Counter(r['axis_c9'] for r in reads if r['result_q8_8']=='13568'))
    need(oracle[11]==11929 and oracle[10]==11110 and oracle[114]==oracle[25]==13568,'counterexample')
    trace=rows(data['observed/trace.csv'])
    stats=rows(data['observed/engine_status.csv'])
    summary=dict(k.split('=',1) for k in data['observed/summary.txt'].decode().split())
    need(len(trace)==2250 and len(stats)==10*(len(trace)-1),'trace size')
    addr='463c 463d 463e 463f 4640 4641 4642 4643 4649 46ce'.split()
    for i,r in enumerate(trace[:-1]):
        block=stats[i*10:i*10+10]
        need([x['address'] for x in block]==addr and all(x['cycle']==r['cycles'] for x in block),'status tick')
        need(all(x['raw_value']==r[x['address'].upper()] for x in block[-3:]),'status value')
    t=[int(x['cycles']) for x in trace]
    d=[b-a for a,b in zip(t,t[1:])]
    need(t[0]==0 and min(d[:-1])>=16000 and d[-1]>0 and str(t[-1])==summary['model_cycles'] and trace[-1]['step']==summary['steps'],'trace tail')
    result['trace']={'rows':len(t),'status_rows':len(stats),'cross_field_matches':3*(len(t)-1),'min_regular_delta':min(d[:-1]),'max_regular_delta':max(d[:-1]),'last_delta':d[-1],'end':t[-1]}
    print(json.dumps(result,sort_keys=True,ensure_ascii=False,indent=2))
if __name__=='__main__':
    main()
