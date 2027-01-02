// A separate, reproducible virtual-calibration worker. The sealed read-only worker is unchanged.
const fs = require('node:fs'), path = require('node:path'), crypto = require('node:crypto'), assert = require('node:assert/strict')
const source = process.argv[2], out = process.argv[3]
assert(source && out, 'usage: node build_virtual_loop.cjs MONITOR_SOURCE OUTPUT')
fs.mkdirSync(out, {recursive:true})
for (const name of ['board.inc','ranges.inc','logical_io_window.inc','iac_window.h','core58.inc'])
  fs.copyFileSync(path.join(source,name),path.join(out,name))
let cpp=fs.readFileSync(path.join(source,'engine.cpp'),'utf8').replace(/\r\n/g,'\n')
assert.equal(crypto.createHash('sha256').update(cpp).digest('hex'),'02bdac60aa7f5868f48db1635f069a82723d7b9b171ecc95e73121eece016614','review upstream worker before changing its grammar')
function change(from,to) {assert.equal(cpp.split(from).length,2,from);cpp=cpp.replace(from,to)}
change('int main(int argc,char** argv){',`
static string hexbody(const mcs96_device& c,unsigned id) {
 ostringstream s;s<<hex<<setfill('0');
 for(auto a=ranges[id-1].begin;a<ranges[id-1].end;++a)s<<setw(2)<<unsigned(c.mem[a]);
 return s.str();
}
static bool validhex(const string& s,unsigned n) {
 return s.size()==n*2 && all_of(s.begin(),s.end(),[](char ch){return (ch>='0'&&ch<='9')||(ch>='a'&&ch<='f');});
}
int main(int argc,char** argv){`)
change(' u64 steps=0;', ' auto expected_image=c.mem; // writable map bodies, immutable code, axes and mask\n u64 steps=0;')
change('  if(!(cin>>action>>rpm)||action>1||rpm>6800000)return 4;',`
  if(!(cin>>action))return 4;
  while(action==2) {
   unsigned id;string before,after;
   if(!(cin>>id>>before>>after)||id<1||id>99)return 9;
   auto r=ranges[id-1];const unsigned n=r.end-r.begin;
   if(!validhex(before,n)||!validhex(after,n)||before!=hexbody(c,id)) {
    cout<<"REJECT STALE_OR_INVALID_MAP"<<endl;
   } else {
    for(unsigned i=0;i<n;++i)c.mem[r.begin+i]=expected_image[r.begin+i]=u8(stoul(after.substr(i*2,2),nullptr,16));
    cout<<"A "<<id<<" "<<hexbody(c,id)<<endl;
   }
   if(!(cin>>action))return 4;
  }
  if(!(cin>>rpm)||action>1||rpm>6800000)return 4;`)
change('!equal(rom.begin(),rom.end(),c.mem.begin()+32768)', '!equal(expected_image.begin()+32768,expected_image.end(),c.mem.begin()+32768)')
fs.writeFileSync(path.join(out,'engine.cpp'),cpp)
console.log('Generated native virtual loop: closed map-body whitelist; compare, apply, readback; no port API')
