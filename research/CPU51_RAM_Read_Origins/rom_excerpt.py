"""Pin original stock B25 ROM and record exact bytes at observed PCs (not disassembly)."""
import sys,pathlib,csv
from ram_origin import IDENT,sha,require
b=pathlib.Path(sys.argv[1]).read_bytes()
require(len(b)==32768 and sha(b)==IDENT['rom_sha256'],'ROM SHA/length')
pcs=[0xa031,0xa034,0xe0c1,0xe0ae,0xccfb,0xc35e,0xe271,0xda4e,0xda51,0xdab8,0xdae1]
with pathlib.Path(sys.argv[2]).open('x',newline='') as f:
 w=csv.writer(f,lineterminator='\n');w.writerow(['pc','rom_offset','bytes_at_pc_8byte_window','rom_sha256'])
 for pc in pcs:
    o=pc-0x8000;w.writerow([f'{pc:04X}',f'{o:04X}',b[o:o+8].hex(' ').upper(),IDENT['rom_sha256']])
require(b[0x2031:0x2037]==bytes.fromhex('B0 8C 24 98 00 8D'),'split PC bytes')
print('PASS original 32768-byte B25 ROM SHA; 11 exact PC byte windows; A031/A034 exact six bytes')
