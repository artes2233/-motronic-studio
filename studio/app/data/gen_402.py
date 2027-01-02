#!/usr/bin/env python3
"""Build 402 profiles with offline edits restricted to named, scaled tables from the owner's archive.
Layout, axes and sums are validated on every input. No firmware changes.
Names/scales for the documented maps are corroborated by data positions in
the independent Motronic 3.1 402 SW 7098 description; other roles stay unknown.
Usage: gen_402.py archive-directory manifest.json output.json
"""
import hashlib, json, pathlib, sys
from collections import defaultdict, Counter

def le(d,a):
    return int.from_bytes(d[a:a+2],'little')

def axis(d,a,z):
    n=d[a+1]
    assert 1<=n<=32 and a+2+n<=z
    st=d[a+2:a+2+n]
    assert sum(st)<=256 and all(st[:-1])
    values=[256-sum(st[i:]) for i in range(n)]
    assert all(0<=v<=255 for v in values)
    assert all(x<y for x,y in zip(values,values[1:]))
    v=d[a]
    # Physical axis scales reported in the 7098 reference; other axes remain RAW.
    known={0xcf:('Обороты, об/мин',40,0,0),
           0xd4:('Температура воздуха, °C',.75,-48,1),
           # D5 is described as load × 0.715 in the 7098 reference,
           # but neither a physical unit nor a measured transfer is given.
           0xd5:('Нагрузка D5, усл. ед. (шкала 7098)',.715,0,3),
           0xd7:('Температура ОЖ, °C',.75,-48,1),
           0xd8:('Напряжение, В',.068,0,2),
           0x21:('Дроссель, °',.5625,0,1)}
    t,k,b,dec=known.get(v,(f'Дескриптор {v:02X}, RAW',1,0,0))
    return dict(var=f'{v:02X}',at=a+2,raw=values,t=t,k=k,b=b,dec=dec),a+2+n

# Midas, Motronic 3.1 rev.1.1, March 2010, §§10/18, 7098.
# The late layout inserts 24 bytes before this sequence; verify the
# corresponding directory entries and independent matching table contents.
LAMBDA_SLOTS=((0x7870,6),(0x787e,6),(0x788a,4),(0x7894,4),(0x789e,4))

def lambda_slots(early):
    return [(at+(0 if early else 0x18),n) for at,n in LAMBDA_SLOTS]

def named(early):
    def sc(k,b,unit,dec):return dict(k=k,b=b,unit=unit,dec=dec)
    fuel=sc(100/128,0,'% базового',1)
    ign=sc(.75,-22.5,'° до ВМТ',2)
    return {
       0x7072:('Холостой ход: целевые обороты','Холостой ход',4,1,sc(40,0,'об/мин',0)),
       0x70b9:('Поправка впрыска по напряжению','Топливо',5,1,None),
       0x7210:('Топливо: холостой ход','Топливо',6,3,fuel),
       0x7234:('Топливо: полный газ','Топливо',16,1,fuel),
       0x7264:('Топливо: частичная нагрузка','Топливо',16,12,fuel),
       0x7369:('Топливо: возврат после отсечки','Топливо',6,7,None),
       0x74c3:('Переходная коррекция','Топливо',6,6,None),
       0x74f1:('Зажигание: холостой ход','Зажигание',8,1,ign),
       0x7525:('Зажигание: полный газ','Зажигание',16,6,ign),
       0x75a5:('Зажигание: частичная нагрузка','Зажигание',16,12,ign),
       0x7706:('Время накопления катушек','Зажигание',12,7,None),
       **{at:(f'Лямбда-регулирование: таблица {i+1}/5','Лямбда-зонд',n,1,None)
          for i,(at,n) in enumerate(lambda_slots(early))},
    }

def parse(d, rec):
    assert len(d)==32768 and hashlib.sha256(d).hexdigest()==rec.get('imageSha',rec['sha'])
    assert d[0x7e16:0x7e20][::-1]==b'0261200402'
    assert d[0x7e20:0x7e2a][::-1].decode()==rec['sw']
    assert le(d,0x6b1e)==(46176 if rec['engine']=='M50B20' else 43478)
    early=rec['sw'] in ['1267357027','1267357098']
    directory=0x7a46 if early else 0x7a5e
    n=101 if early else 103
    end=directory+2*n+6
    assert sum(d[0x6b00:end])&65535==int.from_bytes(d[end:end+2],'big')
    p=[le(d,a)-0x8000 for a in range(directory,directory+2*n,2)]
    assert p==sorted(set(p)) and p[0]==0x7044 and p[-1]<directory
    # A final word immediately before the directory points to itself. It
    # is not part of the last map.
    assert le(d,directory-2)==directory-2+0x8000
    maps=[]; shape=[]; ranges=[]; known=named(early); lambdas=dict(lambda_slots(early))
    for j,(a,z) in enumerate(zip(p,p[1:]+[directory-2])):
        ax,u=axis(d,a,z); axs=[ax]; rows=len(ax['raw']);cols=1
        if u+rows!=z:
            ax2,u=axis(d,u,z);axs.append(ax2);cols=len(ax2['raw'])
            assert u+rows*cols==z
        for x in axs:shape.append(dict(at=x['at']-2,hex=d[x['at']-2:x['at']].hex()))
        ranges.append((u,z))
        info=known.get(u)
        if info:
            title,group,r,c,scale=info;assert (r,c)==(rows,cols)
            proof='xdf' if rec['sw']=='1267357098' else 'm402'
            note='Назначение и формула по опубликованному описанию 402/7098; адрес, оси и размеры сверены в этом файле, физически не проверено. Редактирование только в документированных числовых шкалах.'
            if u in lambdas:
                assert len(axs)==1 and ax['var']=='CF'
                proof='m402'
                note=('Группа из пяти таблиц обратной связи по лямбда-зонду по описанию 402/7098. '
                      + ('Адрес и форма совпадают.' if early else 'Перенос группы на +0x18 подтверждён каталогом и сравнением байтов с 7098 того же двигателя; во второй таблице возможны иные значения.')
                      + ' Индивидуальная функция, физические единицы и активность на двигателе не установлены; RAW, только просмотр.')
        else:
            title=f'Таблица {j+1:03d} ({u:04X})';group='Назначение неизвестно';scale=None;proof='none'
            note='Штатный указатель, заголовки осей и точная длина таблицы проверены. Назначение и единицы значений не установлены. Только просмотр.'
        # The application keeps first axis = rows, second = columns, matching m31.
        maps.append(dict(id=100000+u,addr=u,rows=rows,cols=cols,bits=8,axes=axs,
                         title=title,group=group,main=bool(info),proof=proof,scale=scale,note=note,no=''))
    assert len(maps)==n and len([m for m in maps if m['main']])==len(known)==16
    assert sum(a['var']=='D5' for m in maps for a in m['axes'])==14
    assert {m['addr'] for m in maps if m['group']=='Лямбда-зонд'}==set(lambdas)
    assert all(z<=a for (_,z),(a,_) in zip(ranges,ranges[1:]))
    assert Counter(m['cols']>1 for m in maps)==Counter({False:74 if early else 76,True:27})
    maps.sort(key=lambda m:(not m['main'],m['group'],m['addr']))
    ident='402_'+rec['sw'][-4:]+'_'+rec['engine'][3:].lower()
    # Only values of the 7 independently documented scaled maps may differ.
    # Everything else (including axes, pointers, code and undocumented tables)
    # is covered by the immutable-image fingerprint.
    edit_ranges=sorted([[m["addr"],m["rows"]*m["cols"]] for m in maps if m["main"] and m["scale"] is not None])
    assert len(edit_ranges)==7
    holes=sorted(edit_ranges+[[end,2]])
    parts=[]; position=0
    for at,num in holes:
        assert position < at
        parts.append([position,at-position])
        position=at+num
    parts.append([position,len(d)-position])
    immutable_hash=hashlib.sha256(b"".join(d[a:a+n] for a,n in parts)).hexdigest()
    return dict(id=ident,title=f"Bosch 0 261 200 402 / {rec['sw']} ({rec['engine']}, файл)",engine=rec['engine'],
        code=rec['sw'],size=len(d),base=0,start=0x6b00,end=end,
        sums=[dict(a=0x6b00,b=end,at=end,hi=True)],sign=[dict(at=directory,hex=d[directory:directory+2*n].hex())],
        shape=shape,same=[],program=dict(sha=immutable_hash,parts=parts),editRanges=edit_ranges,
        ref='Образ из архива владельца, ограниченная офлайн-правка',refCode=False,referenceOnly=False,mapEditOnly=True,dir=0,
        caution='402: только офлайн. Правка семи документированных карт, остальные и все оси только просмотр. Запуск и физические шкалы не проверены.',
        proto=dict(kind='file',name='Bosch Motronic 3.1'),cells={},desc=0,maps=maps)

def signature(p):
    return (p['sign'],p['shape'],p['sums'],p['editRanges'],p['program']['parts'],[(m['id'],m['rows'],m['cols'],
            [(a['var'],a['at'],len(a['raw'])) for a in m['axes']]) for m in p['maps']])

if __name__=='__main__':
    root, manifest, out=map(pathlib.Path,sys.argv[1:])
    groups=defaultdict(list)
    captures=[]
    records=json.loads(manifest.read_text())
    for rec in records:
        source=(root/rec['path']).read_bytes()
        assert len(source)==rec.get('containerBytes',32768) and hashlib.sha256(source).hexdigest()==rec['sha']
        # Only a byte-identical mirrored 27C512 container is normalized. The
        # archive hash identifies the original container, imageSha the 32 KiB EPROM.
        if len(source)==65536:
            assert rec.get('imageSha') and source[:32768]==source[32768:]
            source=source[:32768]
        p=parse(source,rec)
        groups[p['id']].append(p)
        early=rec['sw'] in ['1267357027','1267357098']
        # Include exact descriptor/header, encoded axis and body. No byte
        # matching across different engine sizes or unrelated image families.
        captured=tuple(source[at-n-2:at+n] for at,n in lambda_slots(early))
        captures.append((rec['sw'],rec['engine'],captured))
    # Four of five complete table records match the independent 7098
    # images of each engine. Slot 2 differs with calibration/variant; only
    # its descriptor, shape and position are established there.
    for sw,engine,captured in captures:
        refs=[b for other,kind,b in captures if other=='1267357098' and kind==engine]
        assert refs and any(all(captured[i]==b[i] for i in (0,2,3,4)) for b in refs)
        if sw not in ['1267357027','1267357098'] and engine=='M50B20':
            assert captured in refs
    print('PASS all 23 originals: 5 x lambda group structure, 4 x exact table records within engine; 14 D5 axes/profile')
    profiles=[]
    for key,ps in sorted(groups.items()):
        p=ps[0]
        assert all(signature(q)==signature(p) for q in ps)
        p['program']['sha']=' '.join(sorted(set(q['program']['sha'] for q in ps)))
        profiles.append(p)
        print(key,len(ps),'images',len(p['maps']),'maps',sum(m['main'] for m in p['maps']),'named')
    assert len(profiles)==6 and len(records)==23
    out.write_text(json.dumps(profiles,ensure_ascii=False,separators=(',',':'))+'\n')
