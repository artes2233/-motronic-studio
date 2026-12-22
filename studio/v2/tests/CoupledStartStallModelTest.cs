using System;

namespace MotronicNative {
internal static class CoupledStartStallModelTest {
 static void Ok(bool condition,string label){if(!condition)throw new Exception(label);}
 static void Main(){
  var p=new ApproxM50(new int[1024]);p.ResetStationary(82);p.UncalibratedCoupling=true;p.GeometricStart=true;
  p.Step(.01,null);double a=p.Afr;
  // LG1 solves the plenum orifice numerically; inlet roundoff is not cylinder pumping.
  Ok(p.CylinderAirflow==0&&Math.Abs(p.Airflow)<1e-5&&p.Rpm==0&&p.Torque==0,"stationary: no cylinder pumping or torque");
  p.Step(.01,null);
  Ok(Math.Abs(a-(14.7+(24-14.7)*.06))<1e-9&&Math.Abs(p.Afr-(a+(24-a)*.06))<1e-9,"one AFR integration per step, no fallback reset");
  p.Starter=true;for(int i=0;i<5;i++)p.Step(.01,null);
  Ok(p.Rpm>0&&p.Rpm<350&&p.Airflow>0,"low speed real rotation pumps air");
  p.Starter=false;double before=p.Rpm;double energyBefore=p.LastCoupledStep.CombustionJ;p.Step(.01,null);
  Ok(p.Rpm<before&&p.Rpm>0&&p.Airflow>0,"unpowered coast still pumps below 350 RPM while speed declines");
  Ok(p.LastCoupledStep.CombustionJ==0&&energyBefore==0&&p.Torque==0,"no substitute fuel or spark");
  var stock=new ApproxM50(new int[1024]);stock.ResetStationary(82);stock.Step(.01,null);
  Ok(stock.Afr==14.7&&stock.Airflow==0&&stock.Rpm==0,"legacy plant unaffected");
  Console.WriteLine("LG1 geometric plant coast: RPM {0:F3} -> {1:F3}; air {2:F4} g/s; torque {3:F2} Nm",before,p.Rpm,p.Airflow,p.Torque);
 }
}
}
