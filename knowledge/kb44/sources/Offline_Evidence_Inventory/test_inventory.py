import csv
import hashlib
import io
import json
from pathlib import Path
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
import warnings
import zipfile
import zlib

from evidence_inventory import inventory

class T(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
    def make(self,entries,compression=zipfile.ZIP_DEFLATED):
        p=self.root/'evidence.zip'
        with warnings.catch_warnings():
            warnings.simplefilter('ignore',UserWarning)
            with zipfile.ZipFile(p,'w',compression=compression) as z:
                for n,d in entries:z.writestr(n,d)
        return p
    def test_inventory_content_hashes_duplicate_payload_and_verified_manifest(self):
        p=self.make([('a/',b''),('a/один.csv',b'x'),('copy.csv',b'x'),('other.txt',b'y')])
        whole=p.read_bytes()
        r=inventory(p)
        self.assertEqual(r['status'],'VERIFIED',r)
        self.assertEqual((r['input_sha256'],r['unique_file_contents'],r['identical_content_groups']),
                         (hashlib.sha256(whole).hexdigest(),2,1))
        self.assertEqual([m['crc'] for m in r['members']],['ok']*4)
        group=next(g for g in r['content_groups'] if len(g['indices'])==2)
        self.assertEqual(group['indices'],[1,2])
        f=self.root/'manifest.csv'
        with f.open('w',newline='') as q:
            w=csv.writer(q);w.writerow(['member','sha256','size'])
            for m in r['members']:
                if 'sha256' in m:w.writerow([m['name'],m['sha256'],m['size']])
        self.assertEqual(inventory(p,f)['status'],'VERIFIED')
        with f.open('a') as q:q.write('missing.txt,'+'0'*64+',1\n')
        self.assertIn('manifest_missing_or_ambiguous',codes(inventory(p,f)))
        self.assertEqual(p.read_bytes(),whole)
    def test_traversal_link_collision_and_non_overwrite(self):
        s=zipfile.ZipInfo('link')
        s.create_system=3;s.external_attr=(stat.S_IFLNK|0o777)<<16
        p=self.make([('../outside',b'e'),('C:/temp/item',b'f'),('/etc/example',b'z'),
                     ('xy/../z',b'a'),('con.txt',b'b'),('Case.csv',b'a'),
                     ('case.csv',b'b'),('case.csv',b'b'),('prefix',b'x'),('prefix/child',b'y'),(s,b'../target')])
        r=inventory(p)
        self.assertEqual(r['status'],'REJECTED')
        self.assertEqual(codes(r).count('unsafe_member_name'),5)
        self.assertIn('unsafe_nonregular_member',codes(r))
        self.assertIn('duplicate_member_name',codes(r))
        self.assertIn('member_path_prefix_conflict',codes(r))
        self.assertFalse((self.root.parent/'outside').exists())
        proc=subprocess.run([sys.executable,'-B',__file__.replace('test_inventory','evidence_inventory'),str(p),'-o',str(p)],
                            capture_output=True)
        self.assertEqual(proc.returncode,1)
        self.assertTrue(zipfile.is_zipfile(p))
    def test_crc_and_forged_short_uncompressed_size(self):
        p=self.make([('a.txt',b'abcdefghijk')],zipfile.ZIP_STORED)
        raw=bytearray(p.read_bytes());raw[30+len('a.txt')]^=1;p.write_bytes(raw)
        r=inventory(p);self.assertEqual(r['members'][0]['crc'],'bad')
        self.assertIn('member_integrity_error',codes(r))
        p=self.make([('a.txt',b'abcdefghijk')])
        raw=bytearray(p.read_bytes());central=raw.index(b'PK\x01\x02')
        for at,value in [(14,zlib.crc32(b'abc')),(22,3),(central+16,zlib.crc32(b'abc')),(central+24,3)]:
            struct.pack_into('<I',raw,at,value)
        p.write_bytes(raw)
        # ZipExtFile's logical EOF can otherwise accept just the forged prefix.
        with zipfile.ZipFile(p) as z:self.assertEqual(z.read('a.txt'),b'abc')
        r=inventory(p);self.assertIn('member_integrity_error',codes(r))
        self.assertNotIn('sha256',r['members'][0])
    def test_limits_and_lying_central_count(self):
        p=self.make([('a',b'x'*10000),('b',b'y'*10000)])
        self.assertIn('member_size_limit',codes(inventory(p,limits={'max_member':100})))
        self.assertIn('compression_ratio_limit',codes(inventory(p,limits={'max_ratio':2})))
        p=self.make([('a',b'x'*10000),('b',b'y'*10000)],zipfile.ZIP_STORED)
        self.assertIn('total_size_limit',codes(inventory(p,limits={'max_total':15000})))
        self.assertIn('central_directory_limit',codes(inventory(p,limits={'max_entries':1})))
        b=bytearray(p.read_bytes());i=b.index(b'PK\x05\x06')
        for k in (i+8,i+10):struct.pack_into('<H',b,k,1)
        p.write_bytes(b)
        self.assertIn('input_or_manifest_error',codes(inventory(p)))
    def test_csv_and_manifest_rejections(self):
        a=self.root/'data.csv'
        a.write_bytes(b'\xef\xbb\xbffield,value\n"one,two",1\n')
        r=inventory(a);self.assertEqual(r['status'],'VERIFIED')
        self.assertEqual(r['csv']['data_rows'],1)
        a.write_bytes(b'value,value\n1,2\n')
        self.assertIn('input_or_manifest_error',codes(inventory(a)))
        a.write_bytes(b'name,value\nx\n')
        self.assertIn('input_or_manifest_error',codes(inventory(a)))
        a.write_bytes(b'name,value\n"x,2\n')
        self.assertIn('input_or_manifest_error',codes(inventory(a)))
        z=self.make([('safe',b'x')])
        a.write_text('member,sha256,size\nsafe,'+'0'*64+',1\nSAFE,'+'0'*64+',1\n')
        self.assertIn('input_or_manifest_error',codes(inventory(z,a)))
    def test_no_execution_and_json_cli(self):
        script=b'import pathlib; pathlib.Path("THIS_MUST_NOT_EXIST").touch()'
        p=self.make([('payload.py',script)])
        tool=Path(__file__).with_name('evidence_inventory.py').resolve()
        q=subprocess.run([sys.executable,'-B',str(tool),str(p)],cwd=self.root,capture_output=True)
        self.assertEqual(q.returncode,0,q.stderr)
        r=json.loads(q.stdout)
        self.assertEqual(r['members'][0]['sha256'],hashlib.sha256(script).hexdigest())
        self.assertFalse((self.root/'THIS_MUST_NOT_EXIST').exists())
def codes(r):return [x['code'] for x in r['issues']]
if __name__=='__main__':unittest.main(verbosity=2)
