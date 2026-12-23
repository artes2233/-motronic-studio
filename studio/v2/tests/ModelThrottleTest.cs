using System;

namespace MotronicNative {
internal static class ModelThrottleTest {
 static void Check(bool condition,string detail){
  if(!condition)throw new InvalidOperationException(detail);
 }
 static void Main(){
  var main=new ApproxM50(new int[1024]);
  var diag=new NamedDiagPlant(new int[1024]);
  Check(main.RawNow()[1]==100 && diag.RawNow()[1]==100,"key-on before a physics step");
  int prior=99;
  for(int pedal=0;pedal<=100;pedal++){
   main.Set(pedal,20); diag.Set(pedal,20);
   int raw=main.RawNow()[1];
   Check(raw==diag.RawNow()[1] && raw>prior,"native producers must match and be monotonic");
   Check((raw>>2)>=10 && (raw>>2)<=246,"healthy sensor crosses a 7951 fault rail");
   Check(main.Tps==pedal && diag.Tps==pedal,"pedal percentage changed");
   if(pedal==25) Check(raw==315 && Math.Abs(main.TpsV-1.575)<1e-9,"quarter travel");
   prior=raw;
  }
  Check(prior==960,"virtual full-scale point");
  main.Set(0,20); diag.Set(0,20);
  Check(main.RawNow()[1]==100 && diag.RawNow()[1]==100,"release before a physics step");
  Check(main.SnapshotRaw(null)[1]==100 && diag.SnapshotRaw(null)[1]==100,"release after physics step");
  Console.WriteLine("PASS TPS RAW100 from key-on; 101 pedal positions; matching native producers; RAW960 at full travel; release RAW100.");
 }
}
}
