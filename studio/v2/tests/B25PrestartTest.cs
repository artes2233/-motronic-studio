using System;
using System.Linq;

namespace MotronicNative {
internal static class B25PrestartTest {
 static B25Prestart Prep(string a,string b){return B25Prestart.Parse(new[]{"startprepared",a,b});}
 static void Reject(string a,string b){
  bool failed=false;try{Prep(a,b);}catch(Exception){failed=true;}
  Data.Need(failed,"Invalid preparation was accepted");
 }
 static void Main(){
  // Synthetic monotonic thermometer, enough to verify channel ownership and parity.
  // No files, profile, worker, ROM or physical interface are opened.
  int[] table=Enumerable.Range(0,1024).Select(x=>110-x/8).ToArray();
  var legacy=new ApproxM50(table);legacy.ResetStationary(82);legacy.Set(0,20);
  var regular=new ApproxM50(table);B25Prestart.Regular.Apply(regular);regular.Set(0,20);
  Data.Need(legacy.RawNow().SequenceEqual(regular.RawNow())&&!B25Prestart.Regular.Requested,"default prestart parity");
  for(int k=0;k<8;k++){
   legacy.Starter=regular.Starter=true;
   for(int s=0;s<4;s++){legacy.Step(.01,null);regular.Step(.01,null);}
   Data.Need(legacy.Rpm==regular.Rpm&&legacy.Ect==regular.Ect&&legacy.RawNow().SequenceEqual(regular.RawNow()),"default cranking bytes changed");
  }
  var hot=new ApproxM50(table);Prep("96","12").Apply(hot);
  var air=new ApproxM50(table);Prep("96","31").Apply(air);
  var fluid=new ApproxM50(table);Prep("4","12").Apply(fluid);
  int[] a=hot.RawNow(),b=air.RawNow(),c=fluid.RawNow();
  Data.Need(hot.Rpm==0&&!hot.Starter&&hot.Ect==96&&hot.Ambient==12,"prepared model advanced before starter");
  Data.Need(Enumerable.Range(0,6).Where(i=>a[i]!=b[i]).SequenceEqual(new[]{4}),"IAT shares a coolant or unrelated model input");
  Data.Need(Enumerable.Range(0,6).Where(i=>a[i]!=c[i]).SequenceEqual(new[]{5}),"coolant shares an intake or unrelated model input");
  Data.Need(Prep("0","0").Requested&&Prep("100","50").Requested,"valid endpoints");
  Reject("-1","20");Reject("101","20");Reject("82","-1");Reject("82","51");Reject("","33");Reject("1.5","20");Reject("82","1e1");
  Console.WriteLine("PASS ROM-independent B25 host model: legacy default byte parity, stationary optional init, separate thermometers, reject out of range");
 }
}
}
