 if(n>=500000&&c.cycles<target)failed=true;
 };
 auto fingerprint=[&](){
  // Continuity observation, not cryptographic attestation and not a RAM dump.
  u64 d=14695981039346656037ULL;
  auto byte=[&](unsigned b){d^=b&255;d*=1099511628211ULL;};
  auto word=[&](u64 x){for(unsigned i=0;i<8;++i)byte(unsigned(x>>(8*i)));};
  for(const auto x:c.mem)byte(x);
  for(const auto x:c.analog)word(x);
  for(const u64 x:{u64(c.PC),u64(c.PPC),u64(c.PSW),u64(c.inst_state),u64(c.cycles),u64(n),life_seq,
      u64(c.t1),u64(c.t2count),u64(c.adc_result),u64(c.adc_deadline),u64(c.busy_at),u64(c.pending_irq)})word(x);
  ostringstream s;s<<hex<<setw(16)<<setfill('0')<<d;return s.str();
 };
 auto state=[&](const string& name,unsigned rev,bool sealed=false){
  const auto fp=fingerprint();ostringstream pc;pc<<hex<<c.PC;
  const unsigned sampled_bits=(seen_pair[0]?1u:0u)|(seen_pair[1]?2u:0u);
  boundaries<<name<<';'<<dec<<rev<<';'<<getpid()<<';'<<c.cycles<<';'<<n<<';'<<pc.str()<<';'<<life_seq
            <<';'<<bool(pending.rev)<<';'<<applied<<';'<<c.analog[0]<<';'<<c.analog[2]<<';'<<sampled_bits<<';'<<fp<<'\n';
  if(!sealed){boundaries.flush();inputs.flush();resume.flush();life_out.flush();read_out.flush();ram_out.flush();}
  else boundaries.finish();
  cout<<"{\"status\":\""<<name<<"\",\"revision\":"<<dec<<rev<<",\"pid\":"<<getpid()<<",\"horizon\":"<<stop
      <<",\"cycle\":"<<c.cycles<<",\"steps\":"<<n<<",\"pc_hex\":\""<<pc.str()<<"\",\"native_seq\":"<<life_seq
      <<",\"pending\":"<<bool(pending.rev)<<",\"applied_pairs\":"<<applied<<",\"raw0\":"<<c.analog[0]
      <<",\"raw2\":"<<c.analog[2]<<",\"sample_seen\":"<<sampled_bits<<",\"fingerprint\":\""<<fp<<"\"}\n"<<flush;
 };
 auto bounded_line=[](string& s){
  s.clear();
  for(char ch;cin.get(ch);){
   if(ch=='\n')return true;
   if(s.size()>=110||ch<32||ch>126)throw runtime_error("invalid command frame");
   s.push_back(ch);
  }
  if(!s.empty())throw runtime_error("partial command frame");
  return false;
 };
 unsigned rev=0;bool finishing=false;
 state("READY",0);
 for(string line;!finishing&&!failed&&bounded_line(line);){
  if(rev>=20)throw runtime_error("command cap");
  istringstream x(line);string op,r,p,o0,o2,v0,v2,extra;
  if(!(x>>op>>r)||decimal(r,20)!=rev+1)throw runtime_error("wrong or repeated revision");
  ++rev;
  if(op=="OBS"){
   if(x>>extra)throw runtime_error("unexpected OBS argument");
   state("PAUSED",rev);
  }else if(op=="ADVANCE"){
   if(!(x>>p)||(x>>extra))throw runtime_error("ADVANCE arguments");
   const unsigned target=decimal(p,LAB_HORIZON);
   if(target<=c.cycles)throw runtime_error("ADVANCE is not future");
   advance(target,rev);
   if(failed||c.cycles<target||c.cycles>target+128)throw runtime_error("advance limit or native fault");
   state("PAUSED",rev);
  }else if(op=="QUEUE"){
   if(!(x>>p>>o0>>o2>>v0>>v2)||(x>>extra))throw runtime_error("QUEUE arguments");
   const unsigned t=decimal(p,LAB_HORIZON),o_0=decimal(o0,1023),o_2=decimal(o2,1023),
       v_0=decimal(v0,767),v_2=decimal(v2,767);
   if(!n||t<c.cycles+1024||t>stop-200000||!(t&1)||queued>=2||pending.rev||
      (applied&&!(seen_pair[0]&&seen_pair[1]))||o_0!=c.analog[0]||o_2!=c.analog[2]||
      v_0<256||v_2<256||v_0==o_0||v_2==o_2)throw runtime_error("pair rejected");
   pending={rev,t,o_0,o_2,v_0,v_2,c.cycles};++queued;
   for(unsigned j=0;j<2;++j)inputs<<"QUEUED;"<<dec<<rev<<';'<<c.cycles<<';'<<t<<';'<<c.cycles<<';'<<j*2
        <<';'<<(j?o_2:o_0)<<';'<<(j?v_2:v_0)<<";0;"<<hex<<c.PC<<'\n';
   state("QUEUED",rev);
  }else if(op=="SEAL"){
   if((x>>extra)||c.cycles<stop||pending.rev||!applied||queued!=applied||!seen_pair[0]||!seen_pair[1]||ev!=events.size())
    throw runtime_error("seal rejected");
   finishing=true;
  }else throw runtime_error("unexpected live command");
 }
 if(!finishing||failed)throw runtime_error("unsealed worker");
 row();
 const bool pins=equal(rom.begin(),rom.end(),c.mem.begin()+32768)&&equal(mask.begin(),mask.end(),c.mem.begin()+8192);
 if(!pins)throw runtime_error("stock guest ROM or mask changed");
 ostringstream report;
 report<<"status=complete steps="<<n<<" model_cycles="<<c.cycles
       <<" events="<<ev+2*applied<<'/'<<events.size()+2*queued<<" resets="<<c.resets<<" watchdog="<<c.wd_resets
       <<" HSI_lost="<<c.capture_drops<<" HSO_overwrite="<<c.overwritten<<" overruns="<<c.overruns<<" collisions="<<c.collisions
       <<" ROM_check=PASS final_4472_raw="<<w(0x4472)<<" final_CD_raw="<<r(0xcd)<<" board_frames="<<emitted
       <<" mask=stock_B25 offline_no_uart_client=1\n";
 summary<<report.str();
 for(auto* f:{&trace,&frames,&speed,&maps,&diag,&stats,&summary,&adc_out,&write_out,&life_out,&ram_out,&read_out,&inputs,&resume})f->finish();
 state("SEALED",rev,true);
 return 0;

