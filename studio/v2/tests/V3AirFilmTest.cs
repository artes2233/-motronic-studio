using System;
using System.Globalization;
using System.Linq;
namespace MotronicNative {
internal static class V3AirFilmTest {
 static void Check(bool cond,string why){if(!cond)throw new Exception(why);}
 static LogicalIoWindowReceipt Receipt(int slot,int raw){
  long l=slot*480000,r=l+480000;
  return new LogicalIoWindowReceipt(("J2 "+String.Join(" ",new long[]{slot,l,r,1,r-8,r-16,r-48,0,0,0,raw%256,raw/256,0,0,0,0,1,r-12,1,0}
   .Select(x=>x.ToString(CultureInfo.InvariantCulture)))).Split(' '));
 }
 static void Main(){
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
