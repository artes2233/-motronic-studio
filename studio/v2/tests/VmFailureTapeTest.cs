using System;
using System.Globalization;
using System.IO;
using System.Linq;

namespace MotronicNative {
internal static class VmFailureTapeTest {
 static void Need(bool ok,string message){if(!ok)throw new Exception(message);}
 internal static int Main(){
  var folder=Path.Combine(Path.GetTempPath(),"MotronicDiagTest-"+Guid.NewGuid().ToString("N"));
  try{
   var tape=new VmFailureTape();
   const string input="1 6101590 521 140 810 441 728 216";
   string last=null;
   for(int i=0;i<VmFailureTape.Capacity+2;i++){
    tape.Sent(i,input);
    if(i<VmFailureTape.Capacity+1){last="S "+i.ToString(CultureInfo.InvariantCulture)+" 640000 960000 80000 6101590 0 152 0 0 0 0 0 0 0";tape.Confirm(i,last);}
   }
   var fault="VM_FAULT cycle=80445438 pc=0xbd9e reset=1 watchdog=0 drops=0 overruns=0 collisions=0";
   var status=Tuple.Create("none_observed",(uint?)null,fault+"\nX-Studio: a-private-token\nVM_FAULT cycle=42 pc=0xffff custom=aabb");
   var exact=Tuple.Create("none_observed",(uint?)3,fault+"\r\n");
   Need(VmFailureTape.ConfirmedFault("worker_eof",exact)=="VM сообщила: сброс виртуального ЭБУ, PC 0xBD9E (такт 80445438).","qualified BD9E");
   Need(VmFailureTape.ConfirmedFault("worker_eof",status)==null,"exit unavailable");
   Need(VmFailureTape.ConfirmedFault("bad_off",exact)==null,"wrong host reason");
   Need(VmFailureTape.ConfirmedFault("worker_eof",Tuple.Create("host_stop",(uint?)3,fault))==null,"host stop");
   Need(VmFailureTape.ConfirmedFault("worker_eof",Tuple.Create("none_observed",(uint?)6,fault))==null,"different exit");
   Need(VmFailureTape.ConfirmedFault("worker_eof",Tuple.Create("none_observed",(uint?)3,fault+"\n"+fault))==null,"ambiguous report");
   Need(VmFailureTape.ConfirmedFault("worker_eof",Tuple.Create("none_observed",(uint?)3,fault+"\nVM_FAULT bad"))==null,"malformed competing fault");
   Need(VmFailureTape.ConfirmedFault("worker_eof",Tuple.Create("none_observed",(uint?)3,fault.Replace("reset=1","reset=0")))==null,"all counters zero");
   Need(VmFailureTape.ConfirmedFault("worker_eof",Tuple.Create("none_observed",(uint?)3,fault.Replace("reset=1","reset=4294967296")))==null,"overflow counter");
   Need(VmFailureTape.ConfirmedFault("worker_eof",Tuple.Create("none_observed",(uint?)3,fault.Replace("reset=1","reset=0").Replace("watchdog=0","watchdog=1"))).Contains("сторожевой таймер"),"watchdog not confused with software reset");
   Need(VmFailureTape.ConfirmedFault("worker_eof",Tuple.Create("none_observed",(uint?)3,fault.Replace("watchdog=0","watchdog=1"))).Contains("несколько признаков"),"combined counters not misclassified");

   var file=tape.Save(folder,"4d678cede3c84e2088b86aee4b08b3fd",new string[5],new DateTime(2026,1,2,3,4,5,DateTimeKind.Utc),"worker_eof","none",status);
   var lines=File.ReadAllLines(file);
   Need(lines.Contains("first_sent_slot=2")&&lines.Contains("sent_slot_count=32770")&&lines.Contains("truncated_prefix=True"),"ring bounds");
   Need(lines.Contains("last_confirmed_slot=32768")&&lines.Contains("last_valid_S="+last),"confirmed S");
   Need(lines.Last()=="32769,SENT_UNCONFIRMED,"+input&&lines.Count(v=>v.Contains(",CONFIRMED_S,"))==VmFailureTape.Capacity-1,"unconfirmed slot");
   Need(lines.Contains("exit_before_cleanup=UNAVAILABLE")&&lines.Contains("worker_stop_requested=none_observed"),"unknown exit");
   Need(lines.Contains("stderr="+fault)&&lines.Contains("stderr_omitted_sample_lines=2")&&!lines.Any(v=>v.Contains("private-token")),"stderr allowlist");
   Need(!Directory.GetFiles(folder,"*.partial").Any(),"atomic rename");
   var stop=new VmFailureTape();stop.SentOff();
   var st=stop.Save(folder,"2da20ae9e07b48bcb4d3c910cc272167",new string[5],DateTime.UtcNow,"bad_off","user_stop",Tuple.Create("none_observed",(uint?)3,""));
   Need(File.ReadAllLines(st).Contains("off_sent_unconfirmed=True")&&File.ReadAllLines(st).Contains("exit_before_cleanup=3"),"failed OFF");
   Console.WriteLine("PASS fault journal: exact sent/confirmed inputs, bounded history, exit metadata, stderr allowlist, atomic file");
   return 0;
  }finally{if(Directory.Exists(folder))Directory.Delete(folder,true);}
 }
}
}
