using System;
using System.Linq;

namespace MotronicNative {
internal static class B25FrostLabTest {
 static void Reject(Action f,string what){
  bool rejected=false;try{f();}catch(Exception){rejected=true;}Data.Need(rejected,what);
 }
 static int[] FixtureTable(int offset){return Enumerable.Range(0,1024).Select(i=>offset-i/4).ToArray();}
 static void CheckTable(int[] table){
  // Deliberately these two fixtures map the same degrees to different codes: only the table decides.
  int expected=Array.IndexOf(table,-20);
  Data.Need(expected>=0&&expected!=960,"synthetic fixture cannot accidentally share exact native code");
  var cold=new ApproxM50(table);
  B25Prestart.Frost.Apply(cold);
  var raw=cold.RawNow();
  Data.Need(cold.Rpm==0&&!cold.Starter&&cold.Ect==-20&&cold.Ambient==-20,"frost was not stationary or temperatures moved");
  Data.Need(raw[4]==expected&&raw[5]==expected,"previous thermometer path did not encode both inputs independently");
  cold.Starter=true;for(int n=0;n<4;n++)cold.Step(.01,null);
  Data.Need(cold.Rpm>0&&cold.Rpm<300&&cold.Ambient==-20&&cold.Ect==-20,"unexpected artificial speed or exhausted frost input");
  Data.Need(cold.RawNow()[4]==expected&&cold.RawNow()[5]==expected,"first crank frame changed prepared sensor values");
  var mixed=new ApproxM50(table);B25Prestart.FrostWarmIntake.Apply(mixed);
  int warmCode=Array.IndexOf(table,20);
  Data.Need(mixed.Ect==-20&&mixed.Ambient==20&&mixed.RawNow()[4]==warmCode&&mixed.RawNow()[5]==expected,"mixed pair not prepared independently");
  mixed.Starter=true;
  double last=mixed.Ect;
  for(int n=0;n<4;n++){
   mixed.Step(.01,null);
   Data.Need(mixed.Ect>last&&mixed.Ect-last<.002,"coolant jumped to warm intake at crank");
   last=mixed.Ect;
  }
  Data.Need(mixed.Ect>-20&&mixed.Ect< -19.99&&mixed.RawNow()[4]==warmCode&&mixed.RawNow()[5]==expected,"first mixed frame did not retain cold coolant input");
  Console.WriteLine("Mixed model coolant after 40 ms: "+mixed.Ect.ToString("F6",System.Globalization.CultureInfo.InvariantCulture)+" C, intake +20 C");
  var standard=new ApproxM50(table);var baseline=new ApproxM50(table);
  B25Prestart.Regular.Apply(standard);baseline.ResetStationary(82);
  standard.Set(0,20);baseline.Set(0,20);standard.Starter=baseline.Starter=true;
  for(int k=0;k<32;k++){
   standard.Step(.01,null);baseline.Step(.01,null);
   Data.Need(standard.Rpm==baseline.Rpm&&standard.RawNow().SequenceEqual(baseline.RawNow()),"default profile changed");
  }
  Reject(()=>standard.ResetStationary(-20),"ordinary ECT bounds changed");
  Reject(()=>standard.Set(0,-20),"ordinary IAT bounds changed");
 }
 static void Main(){
  CheckTable(FixtureTable(160));CheckTable(FixtureTable(180));
  Reject(()=>B25Prestart.Parse(new[]{"startprepared","-20","-20"}),"generic parser must still reject signed inputs");
  Reject(()=>B25Prestart.Parse(new[]{"startprepared","0","51"}),"generic parser bounds changed");
  Reject(()=>B25Prestart.Frost.Apply(new ApproxM50(FixtureTable(260))),"missing frost temperature admitted");
  Reject(()=>new ApproxM50(FixtureTable(160)).ResetFrostLab(10),"arbitrary frost intake admitted");
  Data.Need(!B25Prestart.Regular.Requested&&B25Prestart.Frost.Requested&&B25Prestart.Frost.FrostLab,"mode flags are not distinct");
  Console.WriteLine("PASS fixed B25 Frost Lab: table-dependent two-sensor encoding, first crank, unchanged default and generic rejection; no ROM");
 }
}
}
