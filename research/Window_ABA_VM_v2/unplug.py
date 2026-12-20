# The same setup, completely stop client activity after verified B.
exec(open('run.py').read().split("subprocess.run(['bash'")[0])
s=Path("test.cpp").read_text()
s=s.replace("int v=client.outbound(c.cycles);","int v=client.disconnected?-1:client.outbound(c.cycles);")
s=s.replace("client.on_byte(c.cycles,c.output.back());","if(!client.disconnected)client.on_byte(c.cycles,c.output.back());")
s=s.replace('double hz=', 'assert(client.disconnected&&c.cycles-client.disconnected>40000000);double hz=')
Path('unplug.cpp').write_text(s)
subprocess.run(['g++','-O2','-std=c++17','-I',d/'native-source','unplug.cpp','-o','unplug'],check=True)
for name,path in roms.items():
 for echo in (0,1):
  out=Path('traces')/f'{name}_{echo}_4_unplug_6.csv'
  subprocess.run(['./unplug',name,path,u/'mask.bin',u/'stand_zero.boot.csv',str(echo),'4','loss','6',out],check=True)
