from pathlib import Path
p=Path('zero_wire_peer.h');s=p.read_text()
a='if(valid&&accepting&&!overlap){d.receive9(u8(value),ninth,false);++guest_completed;'
b='''if(valid&&accepting&&!overlap){
      if(!guest_source_is_echo||d.rx_unread)std::cerr<<"RX_OCCUPANCY "<<en<<" "<<d.rx_unread<<" "<<unsigned(d.rx)<<" "<<value<<" "<<guest_source_is_echo<<'\\n';
      d.receive9(u8(value),ninth,false);++guest_completed;'''
assert s.count(a)==1
p.write_text(s.replace(a,b))
