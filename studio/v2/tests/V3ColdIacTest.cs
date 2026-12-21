using System;
using System.Globalization;
using System.Linq;

namespace MotronicNative {
 internal static class V3ColdIacTest {
  static void Ok(bool result,string why){if(!result)throw new Exception(why);}
  static IacWindowReceipt Pair(int slot,double h2,double h3){
   var span=MapClock.NativeSlotTicks;
   var t=new long[]{slot,slot*span,(slot+1)*span,0,0,(long)Math.Round(h2*span),1,1,0,0,0,0,(long)Math.Round(h3*span),1,1,0,0};
   return new IacWindowReceipt(("J1 "+String.Join(" ",t.Select(x=>x.ToString(CultureInfo.InvariantCulture)))).Split(' '));
  }
  static V3ColdIac.Command? Next(V3ColdIac c,int slot,double h2,double h3,bool combustion=true,bool crank=false,
   double ect=-20,int pedal=0,string run="R"){
   return c.Next(run,slot,slot*MapClock.NativeSlotTicks,Pair(slot-1,h2,h3),combustion,crank,700,ect,pedal,68);
  }
  static void Main(){
   var pos=new V3ColdIac("R",1);var neg=new V3ColdIac("R",-1);
   for(int slot=1;slot<=15;slot++){
    var a=Next(pos,slot,.72,.28);var b=Next(neg,slot,.72,.28);
    Ok(a.HasValue==(slot==15)&&b.HasValue==(slot==15),"require 15 adjacent stable two-channel samples");
    if(a.HasValue)Ok(Math.Abs(a.Value.Opening-68)<1e-9&&a.Value.SourceSlot==14,"first reference does not alter the aperture");
   }
   var p=Next(pos,16,.68,.32).Value;var n=Next(neg,16,.68,.32).Value;
   Ok(Math.Abs(p.Opening-74.8)<1e-9&&Math.Abs(n.Opening-61.2)<1e-9&&p.SourceSlot==15&&p.High2>.67&&p.High3>.31,
    "both signs respond to one prior qualified J1 pair");
   var baseAir=V3AirFilm.StepAir(null,700,0,68,-20,-20,.01);
   var openedAir=V3AirFilm.StepAir(baseAir,700,0,p.Opening,-20,-20,.01);
   var closedAir=V3AirFilm.StepAir(baseAir,700,0,n.Opening,-20,-20,.01);
   Ok(openedAir.IacGs>closedAir.IacGs&&openedAir.FreshGs>closedAir.FreshGs,"aperture changes physical bypass in the virtual model");
   Ok(!Next(pos,16,.68,.32).HasValue,"one receipt cannot be used twice");
   Ok(!Next(pos,17,.68,.32).HasValue,"next has no reference after replay");
   Ok(!pos.Next("R",18,18*MapClock.NativeSlotTicks,null,true,false,700,-20,0,68).HasValue,"missing telemetry falls back");
   Ok(!Next(pos,19,.68,.32,run:"other").HasValue,"foreign run falls back");
   for(int slot=20;slot<35;slot++)Ok(!Next(pos,slot,slot%2==0?.72:.60,slot%2==0?.28:.40).HasValue,"unstable reference not learned");
   Ok(!Next(neg,17,.68,.32,crank:true).HasValue,"never command during cranking");
   Ok(!Next(neg,18,.68,.32,combustion:false).HasValue&&!Next(neg,19,.68,.32,pedal:4).HasValue&&
    !Next(neg,20,.68,.32,ect:75).HasValue,"no combustion, no idle, or warm: normal fallback");
   var plant=new ApproxM50(new int[1024]);
   plant.ResetStationary(20);plant.Set(0,20);plant.V3Model=true;plant.V3WithLg1=true;plant.GeometricStart=true;
   plant.UncalibratedCoupling=true;plant.IacHypothesis=1;plant.Starter=true;
   for(int k=0;k<18;k++)plant.Step(.01,null);
   plant.Starter=false;
   var optedIn=plant.Fork();var fallback=plant.Fork();
   optedIn.Step(.01,null,p);fallback.Step(.01,null);
   Ok(optedIn.IdleControl==V3ColdIac.ActiveLabel&&fallback.IdleControl=="MODEL_FALLBACK"&&optedIn.IacAirflow>fallback.IacAirflow&&
    optedIn.Iacv>fallback.Iacv&&Math.Abs(optedIn.Rpm-fallback.Rpm)<1e-9&&optedIn.LastCoupledStep.CombustionJ==0,
    "real plant hook moves air, does not inject starter or combustion torque or set RPM");
   Console.WriteLine("V3 cold IAC fixture: two signed model hypotheses, fresh paired windows, lag and virtual airflow; no speed target");
  }
 }
}
