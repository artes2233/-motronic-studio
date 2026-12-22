from pathlib import Path

# Only in a disposable wire test peer; the supported Studio build is unchanged.
p=Path('zero_wire_peer.h');s=p.read_text()
def one(a,b):
    global s
    assert s.count(a)==1,(a,s.count(a))
    s=s.replace(a,b)
one('unsigned byte=0,cells=0;bool ninth=false;', 'unsigned byte=0,cells=0;bool ninth=false;')
one('void sample(u64 now,bool line,u64 n,u64 d,unsigned count,Handler cb){',
    'void sample(u64 now,bool line,u64 n,u64 d,unsigned count,Handler cb, bool cpu_rx=false){')
one('''    if(item==int(cells)-1){fault=fault||!line;busy=false;cb(start,now,byte,!fault,ninth);return;}
    ++item;''',
'''    // Intel §10.1: SBUF/RI at the last data midpoint; FE is determined
    // separately from the stop sample. The external peer still checks stop
    // before releasing a byte to its application-level parser.
    if(cpu_rx&&item==int(cells)-2)cb(start,now,byte,!fault,ninth,false);
    if(item==int(cells)-1){
     fault=fault||!line;busy=false;
     cb(start,now,byte,!fault,ninth,cpu_rx);
     return;
    }
    ++item;''')
one('bool valid,bool ninth){\n    // Only the simulated UART\'s external RX boundary gets a decoded byte.',
'''bool valid,bool ninth,bool stop_only){
    if(stop_only){
     if(!valid){d.status|=16;++guest_errors;std::cerr<<"CPU_FE "<<st<<" "<<en<<'\\n';}
     return;
    }
    // Only the simulated UART's external RX boundary gets a decoded byte.''')
one(' });\n if(guest_tx.active)', ' },true);\n if(guest_tx.active)')
one('bool valid,bool ninth){\n   if(valid)++peer_completed;', 'bool valid,bool ninth,bool){\n   if(valid)++peer_completed;')
p.write_text(s)

p=Path('core58.inc');b=p.read_bytes();e=b'\r\n' if b'\r\n' in b else b'\n'
s=b.decode().replace('\r\n','\n')
a=' deadline=cycles+bits*bit;ti_at=(con&3)?deadline-bit:deadline;'
assert s.count(a)==1
s=s.replace(a,''' deadline=cycles+bits*bit;ti_at=(con&3)?deadline-bit:deadline;
#if defined(MOTRONIC_UART_TI_LAST_DATA_BOUND)
 // Intel §10.1 prose puts TI at the final data midpoint; Figure 10-1
 // labels the beginning of STOP. Exercise the earlier bound separately,
 // never conflate it with the default timing or force guest-ready.
 if(con&3)ti_at=deadline-bit-bit/2;
#endif''')
p.write_bytes(s.replace('\n',e.decode()).encode())
