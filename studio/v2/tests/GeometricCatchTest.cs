using System;
using System.Globalization;
using System.Linq;
namespace MotronicNative {
internal static class GeometricCatchTest {
 static void Check(bool good,string why){if(!good)throw new Exception(why);}
 static LogicalIoWindowReceipt J2(int slot,int fuel){
  long start=slot*480000,end=start+480000;
  return new LogicalIoWindowReceipt(("J2 "+String.Join(" ",new long[]{slot,start,end,1,end-8,end-16,end-48,
  0,0,0,fuel%256,fuel/256,0,0,0,0,1,end-12,1,0}.Select(x=>x.ToString(CultureInfo.InvariantCulture)))).Split(' '));
 }
 static void Main(){
  var zero=GeometricCharge.Integrate(null,0,20,0,20,.01);
  var a=GeometricCharge.Integrate(60000,550,20,0,0,.01);
  var b=GeometricCharge.Integrate(60000,550,20,0,100,.01);
  Check(zero.CylinderGs==0&&zero.PressurePa>101324.999,"zero rotation has zero cylinder mass flow");
  Check(Math.Abs(b.MassResidualG)<1e-8&&b.BypassGs>a.BypassGs&&b.CylinderGs>a.CylinderGs,"pressure/storage/orifice balance");
  var e=new EngineCoupling("same-run",true);
  Check(e.Next("other",1,480000,J2(0,100),78,3,550).State=="NO_CONTIGUOUS_WINDOW","wrong run denied");
  var x=e.Next("same-run",1,480000,J2(0,100),78,3,550);
  var y=e.Next("same-run",2,960000,J2(1,105),78,3,600);
  Check(x.Geometric&&x.FuelPerCycleGrams.HasValue&&x.Angle.HasValue&&Math.Abs(x.AtRpm(1100)-2*x.AtRpm(550))<1e-10,"charge per cycle follows cadence");
  Check(y.FuelPerCycleGrams.Value>x.FuelPerCycleGrams.Value&&Math.Abs(y.FuelPerCycleGrams.Value/x.FuelPerCycleGrams.Value-1.05)<1e-10,"native relative fuel controls mass-per-cycle");
  var p=new ApproxM50(Enumerable.Range(0,1024).Select(i=>i/8-40).ToArray());p.ResetStationary(82);p.GeometricStart=true;p.UncalibratedCoupling=true;
  Check(p.ManifoldPa==null&&p.Rpm==0,"cold state rest is not seeded with rpm");
  p.Starter=true;for(int i=0;i<10;i++)p.Step(.01,null);
  var rpm=p.Rpm;p.Starter=false;p.Step(.01,null);
  Check(p.Rpm<rpm&&p.Torque==0&&p.CylinderAirflow>0&&p.ManifoldPa.HasValue,"no sustained drive without a qualified native fuel-angle receipt");
  var legacy=new ApproxM50(new int[1024]);legacy.ResetStationary(82);legacy.UncalibratedCoupling=true;
  legacy.Starter=true;for(int k=0;k<5;k++)legacy.Step(.01,null);
  Check(legacy.Rpm>0&&legacy.Rpm<350&&legacy.Airflow>0,"relative-flow mode retains its original starter air");
  legacy.Starter=false;legacy.Step(.01,null);
  Check(legacy.ManifoldPa==null&&legacy.Airflow==0&&legacy.Torque==0,"relative-flow is not silently upgraded to LG1");
  var stock=new ApproxM50(new int[1024]);stock.ResetStationary(82);stock.Step(.01,null);
  Check(stock.ManifoldPa==null&&stock.Afr==14.7&&stock.Rpm==0,"default idle remains the original plant");
  Console.WriteLine("LG1: fixed-pressure orifice control {0:F4}/{1:F4} g/s, low speed {2:F3}->{3:F3} RPM, no combustion",a.CylinderGs,b.CylinderGs,rpm,p.Rpm);
 }
}
}
