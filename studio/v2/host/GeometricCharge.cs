using System;
namespace MotronicNative {
// LG1 pre-registered bench hypothesis. Only the displacement is M50B25 specification.
// No target rpm, no imposed airflow or fuel. Integrate mass in the common intake volume.
internal static class GeometricCharge {
 internal const double AmbientPa=101325,GasR=287.05,Gamma=1.4,PlenumM3=.003,DisplacementM3=.002494,
  Ve=.68,Cd=.65,SeatM=.060,ClosedThrottleMM2=10,BaseBypassMM2=4,FullAdditionalBypassMM2=24;
 internal struct Result {internal double PressurePa,ThrottleGs,BypassGs,CylinderGs,MassResidualG;}
 static double Flux(double p,double chokedPressure,double rt){
  double beta=Math.Max(p,chokedPressure)/AmbientPa;
  return Cd*AmbientPa*Math.Sqrt(Math.Max(0,2*Gamma/((Gamma-1)*rt)*(Math.Pow(beta,2/Gamma)-Math.Pow(beta,(Gamma+1)/Gamma))));
 }
 internal static Result Integrate(double? previousPa,double rpm,double intake,double pedal,double valve,double dt){
  Data.Need(rpm>=0&&intake>=0&&intake<=50&&pedal>=0&&pedal<=100&&valve>=0&&valve<=100&&dt>0&&dt<=.1,"Вне области геометрической модели впуска");
  double rt=GasR*(intake+273.15),a=ClosedThrottleMM2*1e-6+Math.PI*SeatM*SeatM/4*Math.Pow(pedal/100,1.6),
   bypass=(BaseBypassMM2+FullAdditionalBypassMM2*valve/100)*1e-6,criticalPa=AmbientPa*Math.Pow(2/(Gamma+1),Gamma/(Gamma-1)),
   coeff=Ve*DisplacementM3*rpm/120/rt,old=previousPa??AmbientPa,factor=dt*rt/PlenumM3,lo=0,hi=AmbientPa;
  for(int i=0;i<48;i++){
   double p=(lo+hi)/2;
   if(p-old-factor*((a+bypass)*Flux(p,criticalPa,rt)-coeff*p)>0)hi=p;else lo=p;
  }
  double pressure=(lo+hi)/2,f=Flux(pressure,criticalPa,rt),cyl=coeff*pressure,fresh=(a+bypass)*f;
  return new Result{PressurePa=pressure,ThrottleGs=1000*a*f,BypassGs=1000*bypass*f,CylinderGs=1000*cyl,
   MassResidualG=1000*((pressure-old)*PlenumM3/rt-dt*(fresh-cyl))};
 }
}
}
