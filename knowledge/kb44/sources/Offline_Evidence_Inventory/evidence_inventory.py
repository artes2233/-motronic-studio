#!/usr/bin/env python3
"""Offline ZIP/CSV evidence inventory. Never extracts or executes members."""
import argparse
from collections import defaultdict
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import struct
import sys
import unicodedata
import zipfile
import zlib

CHUNK=65536
CSV_BYTES=8*1024*1024
DEFAULTS=dict(max_input=256*1024*1024,max_member=32*1024*1024,max_total=128*1024*1024,max_entries=4096,max_ratio=250)
HEX=re.compile(r'[0-9a-f]{64}\Z')
DEVICE=re.compile(r'(?:con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])\Z',re.I)
FORMATS={zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED}
def issue(report,code,**fields):
    report['issues'].append(dict(code=code,**fields))
def reject_name(raw):
    if not isinstance(raw,str) or not raw or len(raw)>1024:return 'empty_or_long'
    if any(unicodedata.category(x).startswith('C') for x in raw):return 'control_or_unsupported_char'
    if any(c in raw for c in '\\:*?"<>|') or raw.startswith('/'):return 'absolute_or_unsafe_separator'
    name=raw.removesuffix('/')
    parts=name.split('/')
    for p in parts:
        if not p or p in ('.','..') or p[-1:] in ('.',' ') or len(p.encode('utf-8'))>255:
            return 'empty_dot_traversal_or_long_segment'
        normalized=unicodedata.normalize('NFKC',p)
        if (normalized in ('.','..') or normalized[-1:] in ('.',' ') or
            any(c in normalized for c in '/\\:*?"<>|') or DEVICE.fullmatch(normalized.split('.')[0])):
            return 'unsafe_normalized_or_device_segment'
    return None
def cmp_name(raw):
    return unicodedata.normalize('NFKC',raw.removesuffix('/')).casefold()
def open_regular(path):
    flags=os.O_RDONLY|getattr(os,'O_NONBLOCK',0)
    fd=os.open(path,flags)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):raise ValueError('not a regular file')
        return os.fdopen(fd,'rb')
    except BaseException:
        os.close(fd);raise
def signature(f):
    s=os.fstat(f.fileno())
    return (s.st_size,s.st_mtime_ns,s.st_ctime_ns)
def digest_stream(f,limit):
    h=hashlib.sha256();n=0
    while part:=f.read(CHUNK):
        n+=len(part)
        if n>limit:raise ValueError('input exceeds limit')
        h.update(part)
    return h.hexdigest(),n
def count_central(f,size,max_entries):
    """Preflight central directory bound before ZipFile allocates member objects.

    Sized ordinary and single-disk ZIP64 via the tested stdlib EOCD reader;
    reject inconsistent EOCD/central metadata and oversized directory upfront.
    """
    f.seek(0)
    end=zipfile._EndRecData(f)
    if not end:raise zipfile.BadZipFile('missing end record')
    n=end[zipfile._ECD_ENTRIES_TOTAL];cd=end[zipfile._ECD_SIZE]
    if (end[zipfile._ECD_DISK_NUMBER]!=0 or end[zipfile._ECD_DISK_START]!=0
        or end[zipfile._ECD_ENTRIES_THIS_DISK]!=n):raise zipfile.BadZipFile('unsupported split archive')
    if cd>min(size,8*1024*1024) or n>max_entries:return None
    # Use an upper bound on actual entries from the minimum central header size.
    # If the stated count lies, reject by scanning the bounded directory itself.
    marker=end[zipfile._ECD_LOCATION]
    if end[zipfile._ECD_SIGNATURE]==zipfile.stringEndArchive64:
        marker-=zipfile.sizeEndCentDir64 + zipfile.sizeEndCentDir64Locator
    start=marker-cd
    if start<0:raise zipfile.BadZipFile('bad directory bounds')
    f.seek(start);left=cd;seen=0
    while left:
        if left<zipfile.sizeCentralDir:raise zipfile.BadZipFile('truncated central directory')
        h=f.read(zipfile.sizeCentralDir)
        if len(h)!=zipfile.sizeCentralDir:raise zipfile.BadZipFile('truncated central entry')
        a=struct.unpack(zipfile.structCentralDir,h)
        if a[zipfile._CD_SIGNATURE]!=zipfile.stringCentralDir:raise zipfile.BadZipFile('bad central signature')
        extra=a[zipfile._CD_FILENAME_LENGTH]+a[zipfile._CD_EXTRA_FIELD_LENGTH]+a[zipfile._CD_COMMENT_LENGTH]
        left-=zipfile.sizeCentralDir+extra
        if left<0:raise zipfile.BadZipFile('truncated central entry')
        f.seek(extra,io.SEEK_CUR);seen+=1
        if seen>max_entries:return None
    if seen!=n:raise zipfile.BadZipFile('directory count mismatch')
    f.seek(0)
    return n
def member_digest(z,info,limit):
    # Let ZipFile verify names, flags and member overlap before any inflate.
    with z.open(info):pass
    f=z.fp;f.seek(info.header_offset)
    raw=f.read(zipfile.sizeFileHeader)
    if len(raw)!=zipfile.sizeFileHeader:raise zipfile.BadZipFile('truncated local header')
    h=struct.unpack(zipfile.structFileHeader,raw)
    if h[zipfile._FH_SIGNATURE]!=zipfile.stringFileHeader or h[zipfile._FH_COMPRESSION_METHOD]!=info.compress_type:
        raise zipfile.BadZipFile('local compression/header disagrees')
    if h[zipfile._FH_GENERAL_PURPOSE_FLAG_BITS]!=info.flag_bits:
        raise zipfile.BadZipFile('local flags disagree')
    f.seek(h[zipfile._FH_FILENAME_LENGTH]+h[zipfile._FH_EXTRA_FIELD_LENGTH],io.SEEK_CUR)
    digest=hashlib.sha256();crc=0;n=0;remaining=info.compress_size
    dec=None if info.compress_type==zipfile.ZIP_STORED else zlib.decompressobj(-15)
    def update(part):
        nonlocal crc,n
        n+=len(part)
        if n>limit or n>info.file_size:raise ValueError('decompressed size exceeds bound')
        digest.update(part);crc=zlib.crc32(part,crc)
    while remaining:
        raw=f.read(min(CHUNK,remaining))
        if not raw:raise zipfile.BadZipFile('truncated compressed member')
        remaining-=len(raw)
        if dec is None:update(raw);continue
        while raw:
            update(dec.decompress(raw,min(CHUNK,limit-n+1)))
            if dec.unused_data or (dec.eof and remaining):
                raise zipfile.BadZipFile('trailing data after deflate stream')
            raw=dec.unconsumed_tail
    if dec is not None and not dec.eof:raise zipfile.BadZipFile('truncated deflate stream')
    if n!=info.file_size:raise ValueError('actual size differs from header')
    if crc!=info.CRC:raise zipfile.BadZipFile('Bad CRC-32')
    return digest.hexdigest()
def zip_inventory(f,size,limits,report):
    n=count_central(f,size,limits['max_entries'])
    if n is None:issue(report,'central_directory_limit');return
    names=defaultdict(list);digests=defaultdict(list);budget=0
    with zipfile.ZipFile(f) as z:
        infos=z.infolist()
        for index,info in enumerate(infos):
            raw=info.orig_filename  # retains embedded NUL if parser sanitized filename
            ent=dict(index=index,name=raw,kind='directory' if info.is_dir() else 'file',
                compressed_size=info.compress_size,size=info.file_size,header_crc32=f'{info.CRC:08x}',crc='not_checked')
            report['members'].append(ent)
            problem=reject_name(raw)
            if not problem:names[cmp_name(raw)].append(index)
            typ=stat.S_IFMT(info.external_attr>>16)
            if problem:issue(report,'unsafe_member_name',index=index,reason=problem);continue
            if typ not in (0,stat.S_IFREG,stat.S_IFDIR) or (typ==stat.S_IFDIR and not info.is_dir()) or (typ==stat.S_IFREG and info.is_dir()):
                issue(report,'unsafe_nonregular_member',index=index);continue
            if info.flag_bits&1:issue(report,'encrypted_member',index=index);continue
            if info.compress_type not in FORMATS:issue(report,'unsupported_codec',index=index);continue
            if info.file_size>limits['max_member']:
                issue(report,'member_size_limit',index=index);continue
            if info.file_size>max(1,info.compress_size)*limits['max_ratio']:
                issue(report,'compression_ratio_limit',index=index);continue
            if budget+info.file_size>limits['max_total']:
                issue(report,'total_size_limit',index=index);continue
            if info.is_dir() and info.file_size!=0:
                issue(report,'nonempty_directory',index=index);continue
            budget+=info.file_size
            try:sd=member_digest(z,info,info.file_size)
            except (zipfile.BadZipFile,zlib.error,NotImplementedError,RuntimeError,ValueError,OSError,EOFError) as exc:
                ent['crc']='bad' if 'crc' in str(exc).lower() else 'unverified_error'
                issue(report,'member_integrity_error',index=index,error=str(exc)[:220]);continue
            ent['crc']='ok'
            if not info.is_dir():ent['sha256']=sd;digests[sd].append(index)
        for key,indices in sorted(names.items()):
            if len(indices)>1:issue(report,'duplicate_member_name',indices=indices)
        for key,indices in sorted(names.items()):
            p=key.split('/')
            for i in range(1,len(p)):
                parent=names.get('/'.join(p[:i]),[])
                if any(report['members'][j]['kind']=='file' for j in parent):
                    issue(report,'member_path_prefix_conflict',indices=parent+indices);break
    report['content_groups']=[dict(sha256=h,indices=ids) for h,ids in sorted(digests.items())]
    report['unique_file_contents']=len(digests)
    report['identical_content_groups']=sum(len(ids)>1 for ids in digests.values())
def csv_rows(f,limit=CSV_BYTES):
    raw=f.read(limit+1)
    if len(raw)>limit:raise ValueError('CSV exceeds size limit')
    if b'\x00' in raw:raise ValueError('NUL byte in CSV')
    return csv.reader(io.StringIO(raw.decode('utf-8-sig'),newline=''),strict=True)
def csv_inventory(f,size,limits,report):
    rows=iter(csv_rows(f,min(CSV_BYTES,limits['max_input'])))
    header=next(rows,None)
    if not header or len(header)>256 or any(not n.strip() for n in header) or len(set(header))!=len(header):
        raise ValueError('empty, oversized or duplicate CSV header')
    total=0
    for r in rows:
        total+=1
        if total>100000:raise ValueError('CSV row limit')
        if len(r)!=len(header):raise ValueError(f'CSV row {total+1} has wrong column count')
    report['csv']=dict(columns=header,data_rows=total,encoding='UTF-8, comma delimiter')
def load_manifest(path,limits):
    with open_regular(path) as f:
        before=signature(f)
        raw=f.read(min(CSV_BYTES,limits['max_input'])+1)
        if len(raw)>min(CSV_BYTES,limits['max_input']) or signature(f)!=before or len(raw)!=before[0]:
            raise ValueError('manifest exceeds bound or changed')
    rows=iter(csv_rows(io.BytesIO(raw)))
    if next(rows,None)!=['member','sha256','size']:raise ValueError('expected member,sha256,size CSV header')
    out={};names=set()
    for row in rows:
        if len(row)!=3:raise ValueError('invalid manifest row')
        path,h,n=row
        if reject_name(path) or path.endswith('/') or cmp_name(path) in names:
            raise ValueError('unsafe or duplicate manifest member')
        if not HEX.fullmatch(h) or not re.fullmatch(r'[0-9]{1,12}',n):
            raise ValueError('invalid manifest SHA-256 or size')
        if len(out)>=limits['max_entries']:raise ValueError('manifest row limit')
        out[path]=(h,int(n));names.add(cmp_name(path))
    return out,hashlib.sha256(raw).hexdigest()
def verify_manifest(report,expected,digest):
    found=defaultdict(list)
    for m in report['members']:
        if m['kind']=='file':found[m['name']].append(m)
    for name,(h,n) in sorted(expected.items()):
        group=found.get(name,[])
        if len(group)!=1:
            issue(report,'manifest_missing_or_ambiguous',name=name,found=len(group));continue
        m=group[0]
        if (m.get('sha256'),m['size'],m['crc'])!=(h,n,'ok'):
            issue(report,'manifest_content_mismatch',name=name)
    for name in sorted(set(found)-set(expected)):issue(report,'manifest_unlisted_file',name=name)
    report['manifest']=dict(sha256=digest,expected_files=len(expected))
def inventory(path,manifest=None,limits=None):
    lim={**DEFAULTS,**(limits or {})}
    out=dict(schema='motronic-offline-inventory/v1',input_name=path.name,format=path.suffix.lower().removeprefix('.'),
             limits=lim,members=[],content_groups=[],unique_file_contents=0,identical_content_groups=0,issues=[])
    try:
        if out['format'] not in ('zip','csv'):raise ValueError('only local .zip and .csv accepted')
        if manifest is not None and out['format']!='zip':raise ValueError('external ZIP member manifest requires .zip input')
        with open_regular(path) as f:
            before=signature(f)
            if before[0]>lim['max_input']:raise ValueError('input exceeds limit')
            out['input_sha256'],out['input_size']=digest_stream(f,lim['max_input'])
            f.seek(0)
            if out['format']=='zip':zip_inventory(f,out['input_size'],lim,out)
            else:csv_inventory(f,out['input_size'],lim,out)
            if signature(f)!=before or out['input_size']!=before[0]:
                out.pop('input_sha256',None);issue(out,'input_changed_during_scan')
        if manifest is not None:verify_manifest(out,*load_manifest(manifest,lim))
    except (ValueError,UnicodeError,zipfile.BadZipFile,OSError,EOFError,csv.Error) as exc:
        issue(out,'input_or_manifest_error',error=str(exc)[:220])
    out['status']='REJECTED' if out['issues'] else 'VERIFIED'
    return out
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('input',type=Path)
    p.add_argument('--manifest',type=Path,help='externally supplied member,sha256,size CSV')
    p.add_argument('--output','-o',type=Path,help='new JSON file only, never overwrite')
    for k,value in DEFAULTS.items():
        p.add_argument('--'+k.replace('_','-'),type=int,default=value)
    a=p.parse_args();limits={k:getattr(a,k) for k in DEFAULTS}
    if any(not 1<=v<=DEFAULTS[k] for k,v in limits.items()):p.error('limits may be reduced, not increased')
    r=inventory(a.input,a.manifest,limits)
    text=json.dumps(r,ensure_ascii=True,indent=2)+'\n'
    if a.output is None:sys.stdout.write(text)
    else:
        try:
            with a.output.open('x',encoding='utf-8',newline='\n') as f:f.write(text)
        except OSError as exc:
            print(f'report not created: {exc}',file=sys.stderr);return 1
    return 0 if r['status']=='VERIFIED' else 2
if __name__=='__main__':raise SystemExit(main())
