using System;
using System.Globalization;
using System.Linq;
namespace MotronicNative {
internal static class V3AirFilmTest {
 static void Check(bool cond,string why){if(!cond)throw new Exception(why);}
 static LogicalIoWindowReceipt Receipt(int slot,int raw,bool fall=true){
  long l=slot*480000,r=l+480000;
  return new LogicalIoWindowReceipt(("J2 "+String.Join(" ",new long[]{slot,l,r,1,r-8,r-16,r-48,0,0,0,raw%256,raw/256,0,0,0,0,fall?1:0,fall?r-12:0,fall?1:0,0}
   .Select(x=>x.ToString(CultureInfo.InvariantCulture)))).Split(' '));
 }
 static void Main(){
  foreach(double rpm in new[]{0.0,250,500,900,6500}){
   double k=Math.Min(1,Math.Pow(rpm/900,1.2));
   for(int pct=0;pct<=50;pct++)Check(V3AirFilm.ManualBrakeNm(pct,rpm)==pct/100.0*18*k,"lower half preserved");
   Check(V3AirFilm.ManualBrakeNm(100,rpm)==135.5*k,"upper endpoint preserved");
   Check(V3AirFilm.ManualBrakeNm(50.000001,rpm)-V3AirFilm.ManualBrakeNm(50,rpm)<.00001,"no jump at 50%");
  }
  var rest=V3AirFilm.StepAir(null,0,100,100,20,82,.01);
  Check(rest.FreshGs==0&&rest.PressurePa==101325&&rest.MafGs==0,"no endpoint false airflow at KOEO");
  rest.MafGs=4;
  var tail=V3AirFilm.StepAir(rest,0,100,100,20,82,.01);
  Check(tail.FreshGs==0&&Math.Abs(tail.MafGs-4*Math.Exp(-.01/.025))<1e-12,"sensor tail");
  var pumped=V3AirFilm.StepAir(rest,600,0,60,20,82,.04);
  var stoppedAir=V3AirFilm.StepAir(pumped,0,0,60,20,82,.01);
  Check(stoppedAir.ManifoldMassKg>pumped.ManifoldMassKg&&stoppedAir.FreshGs>0&&stoppedAir.CylinderGs==0,"stopped refill");
  var a=V3AirFilm.StepAir(null,840,0,36,20,82,.01);
  var b=V3AirFilm.StepAir(a,840,20,36,20,82,.01);
  Check(a.PressurePa<101325&&a.CylinderGs>0&&b.MafGs<b.FreshGs&&b.FreshGs==b.ThrottleGs+b.IacGs,"manifold / sum / filter");
  Check(Math.Abs(a.ResidualG)<1e-7&&Math.Abs(b.ResidualG)<1e-7,"air mass balance");
  var dose=V3AirFilm.StepFilm(0,.25,18,80,true,.01);
  var gap=V3AirFilm.StepFilm(dose.StoredG,null,18,80,true,.01);
  var stopped=V3AirFilm.StepFilm(gap.StoredG,null,null,80,false,.01);
  Check(dose.StoredG>0&&dose.CylinderGs<.25&&gap.CylinderGs>0&&gap.DeliveredGs==0&&!gap.SparkDeg.HasValue&&stopped.StoredG==gap.StoredG,"film/gap/stationary");
  Check(Math.Abs(dose.ResidualG)<1e-10&&Math.Abs(gap.ResidualG)<1e-10&&Math.Abs(stopped.ResidualG)<1e-10,"fuel mass balance");
  var strict=new EngineCoupling("v3",false,true,false);
  var io=strict.Next("v3",1,480000,Receipt(0,123),78,5,700);
  Check(io.State=="CALIBRATION_REQUIRED"&&!io.Angle.HasValue&&!io.FuelGs.HasValue,"no implicit scale or angle");
  var paired=new EngineCoupling("v3-lg1",true,false,true);
  var command=paired.Next("v3-lg1",1,480000,Receipt(0,122),78,5,700);
  Check(command.FuelGs.HasValue&&command.Angle.HasValue&&command.V3WithLg1,"use existing LG1 explicitly");
  var cold=new EngineCoupling("cold",true,false,true);
  var startup=cold.Next("cold",1,480000,Receipt(0,500,false),100,10,540);
  Check(startup.FromSlot==0&&startup.Raw==500&&!startup.FuelGs.HasValue&&!startup.AnchorRaw.HasValue&&!startup.Angle.HasValue&&
   startup.State=="SPARK_HYPOTHESIS_UNAVAILABLE","fuel-only startup can be observed but must not set the anchor");
  var wrongAngle=cold.Next("cold",2,960000,Receipt(1,700),255,10,540);
  Check(wrongAngle.State=="ANGLE_OUTSIDE_MODEL"&&!wrongAngle.AnchorRaw.HasValue&&!wrongAngle.Angle.HasValue,"out-of-domain phase also must not set the anchor");
  var foreign=cold.Next("other",3,1440000,Receipt(2,6560),100,10,540);
  Check(foreign.State=="NO_CONTIGUOUS_WINDOW"&&!foreign.AnchorRaw.HasValue,"foreign observation cannot set the anchor");
  var catchCommand=cold.Next("cold",3,1440000,Receipt(2,12624),100,10,540);
  Check(catchCommand.State=="ACTIVE_HYPOTHESIS"&&catchCommand.AnchorRaw==12624&&Math.Abs(catchCommand.FuelGs.Value-.84*10/14.7)<1e-12,
   "first complete adjacent observation sets exactly the old model reference gain");
  var stale=cold.Next("cold",3,1440000,Receipt(2,12624),100,10,540);
  var huge=cold.Next("cold",4,1920000,Receipt(3,50497),100,10,540);
  Check(stale.State=="NO_CONTIGUOUS_WINDOW"&&huge.State=="FUEL_RATIO_OUTSIDE_MODEL"&&!huge.FuelGs.HasValue,"no stale reuse or extra tolerance");
  var legacy=new EngineCoupling("legacy",true,false,false);
  var legacyFirst=legacy.Next("legacy",1,480000,Receipt(0,500,false),100,10,540);
  var legacyNext=legacy.Next("legacy",2,960000,Receipt(1,12624),100,10,540);
  Check(legacyFirst.FuelGs.HasValue&&legacyFirst.AnchorRaw==500&&legacyNext.State=="FUEL_RATIO_OUTSIDE_MODEL",
   "old LG1 path and nominally strict V3 remain unchanged");
  var m=new ApproxM50(new int[1024]);m.ResetStationary(82);m.UncalibratedCoupling=true;m.GeometricStart=true;m.V3Model=true;m.V3WithLg1=true;
  m.Starter=true;for(int i=0;i<18;i++)m.Step(.01,null);
  m.Starter=false;m.CoupledActuation=command;m.Step(.01,null);
  Check(m.V3Air.HasValue&&m.V3Film.StoredG>0&&m.LastCoupledStep.CombustionJ>0,"application step really uses V3 charge");
  m.CoupledActuation=paired.Next("different",2,960000,Receipt(1,123),78,5,700);m.Step(.01,null);
  Check(m.LastCoupledStep.CombustionJ==0&&!m.V3Film.SparkDeg.HasValue&&m.V3Film.DeliveredGs==0,"no stale spark / fuel on lost authority");
  m.ResetStationary(82);Check(!m.V3Air.HasValue&&m.V3Film.StoredG==0,"new run resets lag and reservoir");
  Console.WriteLine("V3 model-only: 10ms throttle step; fresh {0:F6} g/s, filtered {1:F6} g/s, film residual {2:E3} g",b.FreshGs,b.MafGs,dose.ResidualG);
 }
}
}
