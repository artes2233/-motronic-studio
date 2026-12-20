import unittest,tempfile,pathlib,sys
from ram_origin import *
def ev(seq,tick,kind,addr,raw,pc='ABCD'):
 return dict(seq=seq,tick=tick,kind=kind,addr=addr,raw=raw,pc=pc,line=seq+1)
class Test(unittest.TestCase):
 def test_unchanged(self):
    r=[ev(1,1,'w',140,9),ev(2,2,'r',140,9),ev(3,3,'w',140,9),ev(4,4,'r',140,9),ev(5,5,'w',140,10),ev(6,6,'w',140,10),ev(7,7,'r',140,10)]
    b,w=walk(r);backward(r,b)
    self.assertEqual([x[2]['seq'] if x[2] else None for x in b],[None,None,5])
    self.assertEqual([x[1]['seq'] for x in b],[1,3,6])
 def test_unseen_read(self):
    with self.assertRaises(ValueError):walk([ev(1,1,'r',140,0)])
 def test_mismatch(self):
    with self.assertRaises(ValueError):walk([ev(1,1,'w',140,0),ev(2,2,'r',140,1)])
 def test_same_tick_sequence(self):
    r=[ev(1,1,'w',140,0),ev(2,1,'w',140,1),ev(3,1,'r',140,1)]
    b,w=walk(r);backward(r,b);self.assertEqual(b[0][1]['seq'],2)
 def test_split_not_word(self):
    r=[ev(1,1,'w',140,0),ev(2,1,'w',141,1),ev(3,2,'r',140,0,'A031'),ev(4,10,'r',141,1,'A034')]
    b,_=walk(r); p,_=pairs(r,b);self.assertEqual(p[0]['word_le_same_pc_tick'],'');self.assertEqual(p[0]['atomicity'],'UNKNOWN')
 def test_gap_unpaired(self):
    r=[ev(1,1,'w',140,0),ev(2,1,'w',141,1),ev(3,2,'r',140,0),ev(7,10,'r',141,1)]
    b,_=walk(r);p,u=pairs(r,b);self.assertEqual(p,[]);self.assertEqual(u,set())
 def test_pin_negative(self):
    src=pathlib.Path(ARCHIVE)
    with tempfile.TemporaryDirectory() as d:
     p=pathlib.Path(d)/'bad.zip';x=bytearray(src.read_bytes());x[-1]^=1;p.write_bytes(x)
     with self.assertRaisesRegex(ValueError,'archive SHA'):load(p)
 def test_order_negative(self):
    raw=b'seq;cycle;pc;kind;address_hex;value;aux\n2;1;aaaa;w;8c;1;0\n1;2;aaaa;r;8c;1;0\n'
    with self.assertRaisesRegex(ValueError,'order'):parse(raw)
if __name__=='__main__':
 ARCHIVE=sys.argv.pop(1);unittest.main(verbosity=2)
