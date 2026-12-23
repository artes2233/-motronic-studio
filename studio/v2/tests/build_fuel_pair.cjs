// Produce build-only sources. No modification to the upstream monitor, ROM or mask.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),assert=require('node:assert/strict')
const src=process.argv[2]||'worker-source',out=process.argv[3]||'pair-build'
fs.mkdirSync(out,{recursive:true})
function pinned(name,sha){
 const s=fs.readFileSync(path.join(src,name),'utf8').replace(/\r\n/g,'\n')
 assert.equal(crypto.createHash('sha256').update(s).digest('hex'),sha,name)
 return s
}
for(const p of ['board.inc','ranges.inc','logical_io_window.inc','iac_window.h'])fs.copyFileSync(path.join(src,p),path.join(out,p))
const core=pinned('core58.inc','ff3bdd1aa81849c1085cc6058dabd091831ed141f357e1c5eb6fe8afab39de0f')
const engine=pinned('engine.cpp','02bdac60aa7f5868f48db1635f069a82723d7b9b171ecc95e73121eece016614')
const next=core.replace('u8 any_r8(u16 a){',[
 'unsigned pair_role=0; u64 pair_slot=0, first_fuel_read=0;',
 'u8 any_r8(u16 a){',
 ' if(pair_role>1 && data_read && a>=0xF11C && a<0xF1DC){',
 '  if(!first_fuel_read)first_fuel_read=cycles;',
 '  const unsigned delta=pair_role==3 && pair_slot>=150 && pair_slot<250?8:0;',
 '  const u8 result=u8(std::min(255u,unsigned(mem[a])+delta));',
 '  data_read(cycles,PPC,a,result);return result;',
 ' }'].join('\n'))
assert.notEqual(next,core)
fs.writeFileSync(path.join(out,'core58.inc'),next)
const cpp=engine.replace('action>1||rpm','action>3||rpm')
.replace('  c.analog[0]=v[0];',[
 '  if(slot==0)c.pair_role=action;',
 '  if(c.pair_role!=action)return 9;',
 '  c.pair_slot=slot;c.first_fuel_read=0;',
 '  c.analog[0]=v[0];'].join('\n'))
.replace('  unsigned count=0;',[
 '  if(action>1) cout<<"L5 "<<action<<" "<<slot<<" "<<c.first_fuel_read<<"\\n";',
 '  unsigned count=0;'].join('\n'))
.replace(' cout<<"INDEX_OK',[
 ' for(auto role:{1,2,3})for(auto slot:{149,150,249,250}){',
 '  c.pair_role=role;c.pair_slot=slot;c.first_fuel_read=0;',
 '  for(unsigned a=0xF11B;a<=0xF1DC;a++){',
 '   c.mem[a]=128;c.PC=a;assert(c.read_pc()==128);',
 '   bool b=role==3&&slot>=150&&slot<250&&a>=0xF11C&&a<0xF1DC;',
 '   assert(c.any_r8(a)==(b?136:128)&&c.mem[a]==128);',
 '  }',
 '  assert((c.first_fuel_read!=0)==(role>1));',
 '  c.mem[0xF11C]=255;assert(c.any_r8(0xF11C)==255);',
 ' }',
 ' cout<<"PASS F0FC data-read layer, fetch and memory unchanged"<<endl;',
 ' cout<<"INDEX_OK'].join('\n'))
assert.ok(cpp.includes('if(action>1) cout')&&cpp.includes('c.pair_slot=slot;c.first_fuel_read=0;'))
fs.writeFileSync(path.join(out,'engine.cpp'),cpp)
