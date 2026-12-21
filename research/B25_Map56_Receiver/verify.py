"""Regression on *source* of qualified Motronic receiver lanes. No guest execution."""
import argparse, hashlib, pathlib, re, subprocess, tempfile

ap=argparse.ArgumentParser()
ap.add_argument('checkout',type=pathlib.Path)
ap.add_argument('--archive-bench',type=pathlib.Path)
ap.add_argument('--experimental',action='append',type=pathlib.Path,default=[])
a=ap.parse_args()
root=a.checkout.resolve()
probe=pathlib.Path(__file__).resolve().with_name('read6041.cpp')
observed={}
def load(p):
 b=p.read_bytes()
 observed[str(p)]=hashlib.sha256(b).hexdigest()
 return b.decode()
def no_raw_rx_override(s,path):
 assert 'b=="BUS"&&id==24640' in s and 'input_bus[0x40]=e.v+1' in s,path
 assert set(re.findall(r'input_bus\[([^\]]+)\]',s))=={'0x40'},path
 assert not re.search(r'\.in1\b|"PIN"',s),path
def run(path,label):
 board=load(path/'board.inc').replace(' ','')
 core=load(path/'core58.inc').replace(' ','')
 assert 'in0=0,in1=0,tx0=0,tx1=255' in board
 assert not re.search(r'\bin1\s*=(?!0)',board)
 assert 'if(addr==0x6041){tx1=v;return;}' in board
 assert 'input_bus{}' in core
 assert 'auto v=input_bus[a-0x6000];u8 value=v?v-1:board.enabled&&a==0x6040?board.in0:board.enabled&&a==0x6041?board.in1:mem[a];'.replace(' ','') in core
 with tempfile.TemporaryDirectory() as temp:
  exe=str(pathlib.Path(temp)/'board-test')
  subprocess.run(['g++','-std=c++17','-O2','-I',str(path),str(probe),'-o',exe],check=True)
  line=subprocess.check_output([exe],text=True).strip()
 print(label,line)
profiles=[('Linux R3','studio/r3/tools','stock_405_model_host.cpp'),
          ('Windows native 1.3.4','studio/windows/v1.3.4/native-source','stock_405_model_host.cpp'),
          ('Windows map-worker 1.3.6','studio/windows/v1.3.6/monitor','engine.cpp')]
for label,base,entry in profiles:
 path=root/base
 no_raw_rx_override(load(path/entry),path)
 run(path,label)
run(root/'studio/vm/VM58','VM58 common receiver')
for path in a.experimental:
 no_raw_rx_override(load(path/'engine.cpp'),path)
 run(path.resolve(),'experimental '+str(path))
if a.archive_bench:
 path=a.archive_bench
 s=load(path/'bench_bounded.cpp')
 assert '(e.id?c.board.in1:c.board.in0)=e.v;' in s
 assert 'c.input_bus[e.id-0x6000]=e.v==256?0:e.v+1;' in s
 run(path.resolve(),'archived generic VM bench (no selected PIN or BUS override)')
 print('Generic engine accepts explicit synthetic PIN or BUS; not tested or considered an OEM data source.')
for p,digest in observed.items():print(digest,p)
