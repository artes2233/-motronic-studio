using System;
using System.IO;
using System.Text;
using System.Threading;
using System.Text.RegularExpressions;

namespace MotronicNative {
internal sealed class VmFailureTape {
 internal const int Capacity=32768;
 readonly int tickHz;
 internal VmFailureTape(int hz=8000000){
  if(hz!=8000000&&hz!=12000000)throw new ArgumentOutOfRangeException("hz");
  tickHz=hz;
 }
 readonly string[] rows=new string[Capacity];
 static readonly Regex FaultLine=new Regex(@"\AVM_FAULT cycle=[0-9]{1,20} pc=0x[0-9A-Fa-f]{1,4} reset=[0-9]{1,10} watchdog=[0-9]{1,10} drops=[0-9]{1,10} overruns=[0-9]{1,10} collisions=[0-9]{1,10}\z",RegexOptions.CultureInvariant);
 // Only a single, internally consistent report from the worker itself qualifies.
 internal static string ConfirmedFault(string failure,Tuple<string,uint?,string> exit){
  if(failure!="worker_eof"||exit==null||exit.Item1!="none_observed"||exit.Item2!=3||String.IsNullOrEmpty(exit.Item3)||exit.Item3.Length>16384)return null;
  string report=null;
  foreach(var row in exit.Item3.Split('\n')){
   string line=row.TrimEnd('\r');
   if(!line.StartsWith("VM_FAULT",StringComparison.Ordinal))continue;
   if(report!=null||!FaultLine.IsMatch(line))return null;
   report=line;
  }
  if(report==null)return null;
  var parts=report.Split(' ');
  ulong cycle;uint pc;
  if(!UInt64.TryParse(parts[1].Substring(6),System.Globalization.NumberStyles.None,Data.Invariant,out cycle)||cycle==0||
    !UInt32.TryParse(parts[2].Substring(5),System.Globalization.NumberStyles.AllowHexSpecifier,Data.Invariant,out pc))return null;
  var values=new uint[5];
  for(int i=0;i<values.Length;i++)
   if(!UInt32.TryParse(parts[3+i].Substring(parts[3+i].IndexOf('=')+1),System.Globalization.NumberStyles.None,Data.Invariant,out values[i]))return null;
  if(values[0]==0&&values[1]==0&&values[2]==0&&values[3]==0&&values[4]==0)return null;
  int active=0,index=-1;
  for(int i=0;i<values.Length;i++)if(values[i]!=0){active++;index=i;}
  string kind=active!=1?"сразу несколько признаков сбоя":
   index==0?(pc==0?"сброс виртуального ЭБУ":"сброс виртуального ЭБУ, PC 0x"+pc.ToString("X4",Data.Invariant)):
   index==1?"сработал сторожевой таймер":index==2?"пропуск захвата сигнала":index==3?"переполнение очереди":"конфликт событий";
  return "VM сообщила: "+kind+" (такт "+cycle.ToString(Data.Invariant)+").";
 }
 long next,lastSlot=-1;
 string lastS;
 bool offSent;
 internal void Sent(long slot,string input){
  if(slot!=next)return;
  rows[(int)(next%Capacity)]=input;
  ++next;
 }
 internal void Confirm(long slot,string rawS){lastSlot=slot;lastS=rawS;}
 internal void SentOff(){offSent=true;}
 internal static string Folder {get {return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"MotronicStudio2","VM-Diagnostics");}}
 // The pump never mutates this tape again once saving has been queued.
 internal void QueueSave(string run,string[] pins,DateTime failureUtc,string failure,string requestedStop,Tuple<string,uint?,string> exit,Action<bool> completed){
  ThreadPool.QueueUserWorkItem(_=>{
   bool saved=false;
   try{Save(Folder,run,pins,failureUtc,failure,requestedStop,exit);saved=true;}catch(Exception){}
   completed(saved);
  });
 }
 internal string Save(string folder,string run,string[] pins,DateTime failureUtc,string failure,string requestedStop,Tuple<string,uint?,string> exit){
  Directory.CreateDirectory(folder);
  var dest=Path.Combine(folder,"VM_"+run+".txt");
  var tmp=dest+".partial";
  bool created=false;
  try{
   using(var stream=new FileStream(tmp,FileMode.CreateNew,FileAccess.Write,FileShare.None))
   using(var w=new StreamWriter(stream,new UTF8Encoding(false))){
    created=true;
    long first=Math.Max(0,next-Capacity);
    w.WriteLine("schema=motronic-vm-failure-v1");
    w.WriteLine("source=B25_VM_HOST_CAPTURE");
    w.WriteLine("run_id="+run);
    string[] names={"rom","mask","worker","boot","ntc"};
    for(int i=0;i<names.Length;i++)w.WriteLine(names[i]+"_sha256="+(pins[i]??"UNAVAILABLE"));
    w.WriteLine("failure_utc="+failureUtc.ToString("o",Data.Invariant));
    w.WriteLine("failure_kind="+failure);
    w.WriteLine("requested_stop="+requestedStop);
    w.WriteLine("worker_stop_requested="+(exit==null?"none_observed":exit.Item1));
    w.WriteLine("exit_before_cleanup="+(exit!=null&&exit.Item2.HasValue?exit.Item2.Value.ToString(Data.Invariant):"UNAVAILABLE"));
    w.WriteLine("tick_hz="+tickHz.ToString(Data.Invariant));
    w.WriteLine("slot_nominal_ticks="+(tickHz/25).ToString(Data.Invariant));
    w.WriteLine("first_sent_slot="+first.ToString(Data.Invariant));
    w.WriteLine("sent_slot_count="+next.ToString(Data.Invariant));
    w.WriteLine("truncated_prefix="+(first>0));
    w.WriteLine("off_sent_unconfirmed="+offSent);
    w.WriteLine("last_confirmed_slot="+lastSlot.ToString(Data.Invariant));
    w.WriteLine("last_valid_S="+(lastS??"UNAVAILABLE"));
    string tail=exit==null?"":exit.Item3??"";
    if(tail.Length>16384)tail=tail.Substring(tail.Length-16384);
    int good=0,skipped=0;
    foreach(var item in tail.Split('\n')){
     string line=item.Trim();if(line.Length==0)continue;
     if(good<32&&line.Length<=192&&FaultLine.IsMatch(line)){w.WriteLine("stderr="+line);good++;}else skipped++;
    }
    w.WriteLine("stderr_omitted_sample_lines="+skipped.ToString(Data.Invariant));
    w.WriteLine("input_columns=action rpm_milli ADC0 ADC2 ADC3 ADC6 MUX0 MUX1");
    w.WriteLine("slot,confirmation,worker_input");
    for(long i=first;i<next;i++)w.WriteLine(i.ToString(Data.Invariant)+","+(i<=lastSlot?"CONFIRMED_S":"SENT_UNCONFIRMED")+","+rows[(int)(i%Capacity)]);
   }
   File.Move(tmp,dest);return dest;
  }finally{if(created&&File.Exists(tmp))try{File.Delete(tmp);}catch(IOException){}catch(UnauthorizedAccessException){}}
 }
}
}
