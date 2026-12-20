"""Apply the read-only maps panel to a new copy of the exact local bench."""
import argparse,hashlib,re,sys
from pathlib import Path

ROOT=Path(__file__).resolve().parent
BASE_HASH='0540bde94539111aff924fd7afd3f8f6a139e3cc19bc83b48dca4fda09beb0c7'
MAP_HASH='33d5e0336e09dcdf054d610a1a76056e139456d42fd2c5ebc7aed6620e1cd3b5'
B25_HASH='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822'
def sha(b):return hashlib.sha256(b).hexdigest()
def replace1(s,old,new):
    if s.count(old)!=1:raise ValueError('Исходный файл не соответствует версии панели.')
    return s.replace(old,new,1)
def apply(base,out):
    manifest=(base/'SHA256SUMS').read_bytes()
    if sha(manifest)!=BASE_HASH:raise ValueError('Выбран не закреплённый архив стенда с ручным режимом.')
    original={}
    for line in manifest.decode('ascii').splitlines():
        h,name=line.split('  ')
        if not re.fullmatch(r'[a-zA-Z0-9_.-]+',name) or name in ('.','..') or name in original:
            raise ValueError('Некорректное имя в манифесте.')
        src=base/name
        data=src.read_bytes()
        if sha(data)!=h:raise ValueError('Не совпал SHA-256: '+name)
        original[name]=(data,src.stat().st_mode&0o777)
    data=(ROOT/'map_preview.json').read_bytes()
    if sha(data)!=MAP_HASH:raise ValueError('Изменился каталог карт.')
    server=original['serve.py'][0].decode()
    server=replace1(server,'REQ_MAX=16384',f"""MAP_HASH='{MAP_HASH}'
def map_bytes():
    with (ROOT/'map_preview.json').open('rb') as f:data=f.read(262145)
    if len(data)>262144 or hashlib.sha256(data).hexdigest()!=MAP_HASH:
        raise ValueError('Каталог карт не соответствует закреплённому SHA-256.')
    return data
REQ_MAX=16384""")
    server=replace1(server,"        if self.path!='/':self.fail(404,'Нет такого ресурса.');return",
        """        if self.path=='/api/maps':
            self.send_data(200,self.server.map_bytes)
            return
        if self.path!='/':self.fail(404,'Нет такого ресурса.');return""")
    server=replace1(server,'                try:s.serve_forever(poll_interval=0.25)',
        '                s.map_bytes=map_bytes()\n                try:s.serve_forever(poll_interval=0.25)')
    page=original['Motronic405_Local.html'][0].decode()
    fragment=(ROOT/'map_panel.html').read_text(encoding='utf-8').replace('BENCH_ROM_SHA_HERE',B25_HASH)
    marker='<fieldset><legend>4. Реальный вывод программного VM</legend>'
    page=replace1(page,marker,fragment+'\n'+marker)
    js=(ROOT/'map_panel.js').read_text(encoding='utf-8')
    if '</script' in js.lower():raise ValueError('Некорректный JS во вставке.')
    page=replace1(page,'</script></html>','</script>\n<script>\n'+js+'\n</script></html>')
    original['serve.py']=(server.encode(),original['serve.py'][1])
    original['Motronic405_Local.html']=(page.encode(),original['Motronic405_Local.html'][1])
    original['map_preview.json']=(data,0o644)
    out.mkdir(exist_ok=False)
    for name,(content,mode) in original.items():
        dest=out/name
        with dest.open('xb') as f:f.write(content)
        dest.chmod(mode)
    updates=''.join(sha(v[0])+'  '+k+'\n' for k,v in sorted(original.items()))
    (out/'SHA256SUMS').write_text(updates,encoding='ascii')
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    try:apply(a.base,a.out)
    except (ValueError,OSError) as ex:print('Панель не установлена: '+str(ex),file=sys.stderr);return 1
    print('Новая копия стенда:',a.out)
    return 0
if __name__=='__main__':raise SystemExit(main())
