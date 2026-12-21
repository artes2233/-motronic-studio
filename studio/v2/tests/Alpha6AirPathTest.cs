using System;
namespace MotronicNative {
internal static class Alpha6AirPathTest {
 static void Need(bool c,string why){if(!c)throw new Exception(why);}
 static ApproxM50 Rig(int sign){return new ApproxM50(new int[1024]){IacHypothesis=sign};}
 static void Step(ApproxM50 p,int count){for(int i=0;i<count;i++)p.Step(.01,null);}
 public static int Main(){
  var a=Rig(1);a.Set(0,20);a.SetIacLogic(.3552,.6448);a.ResetStationary(82);
  bool start=true;
  for(int i=0;i<180;i++){
   if(a.Rpm>650)start=false;
   a.Starter=start&&i<50;
   a.SetIacLogic(.3552,.6448);
   Step(a,4);
  }
  var b=a.Fork();var r=a.Fork();r.IacHypothesis=-1;b.SetIacLogic(.15,.85);r.SetIacLogic(.15,.85);
  Step(a,24);Step(b,24);Step(r,24);
  foreach(var m in new[]{a,b,r}){
   Need(m.Airflow==m.ThrottleAirflow+m.IacAirflow,"split flow not conserved");
   Need(m.IdleControl=="VM_LOGIC_EXPERIMENT"&&m.RawNow()[1]==100&&m.HoldRpm==0,"test not in free warm idle");
  }
  Need(b.IacAirflow>a.IacAirflow&&a.IacAirflow>r.IacAirflow,"winding difference ignored");
  Need(b.RawNow()[0]>a.RawNow()[0]&&a.RawNow()[0]>r.RawNow()[0],"meter did not see bypass air");
  var sham=a.Fork();var load=a.Fork();double pre=load.Rpm;load.Load=35;
  Step(sham,80);Step(load,80);double low=load.Rpm;
  Need(low<pre&&low<sham.Rpm&&load.BrakeNm>sham.BrakeNm,"no response to load step");
  load.Load=11;Step(load,120);Need(load.Rpm>low,"no response to load release");
  a.ResetStationary(82);Step(a,1);
  Need(a.IdleControl=="MODEL_FALLBACK"&&a.Airflow==0,"stale command survived a new start");
  Console.WriteLine("Alpha6 C# MODEL_FIXTURE: fixed pedal ADC {0}/{1}/{2}; free RPM {3:F1} -> {4:F1}, sham {5:F1}, release {6:F1}",
   sham.RawNow()[0],b.RawNow()[0],r.RawNow()[0],pre,low,sham.Rpm,load.Rpm);
  return 0;
 }
}
}
