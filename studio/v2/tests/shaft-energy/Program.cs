// This assembly runs the two production numeric components only. No worker, UI or command receipt is created.
using System;
using System.IO;
using System.Globalization;
namespace MotronicNative {
 internal static class Data { internal static void Need(bool ok,string why) { if(!ok)throw new InvalidDataException(why); } }
 internal static class ShaftEnergyTest {
 static void Near(double a,double b,double t=1e-8) { if(!(Math.Abs(a-b)<=t)) throw new Exception(a+" != "+b); }
 static void Bad(Action a) { try {a();} catch(InvalidDataException){return;} throw new Exception("accepted invalid state"); }
 static void Main() {
  CultureInfo.CurrentCulture=CultureInfo.InvariantCulture;
  var gap=V3AirFilm.StepFilm(.01,null,null,82,true,.01);
  // Mirrors ApproxM50.Step: absent qualified phase nulls the command; cylinder fuel remains known to the model.
  var wet=EngineCoupling.Integrate(850,.01,4,null,0,0,10,4,gap.CylinderGs);
  Near(wet.ChemicalJ,.0006893722029597728*43000); Near(wet.CombustionJ,0); Near(wet.Nm,0);
  Near(wet.ShaftDeltaJ,wet.CombustionJ+wet.StarterJ-wet.BrakeJ-wet.LossJ);
  var cmd=new EngineCoupling.Input{FuelGs=.25,Angle=20,State="ACTIVE_HYPOTHESIS"};
  var dry=EngineCoupling.Integrate(850,.01,4,cmd,0,0,10,4,0);
  Near(dry.ChemicalJ,0);Near(dry.CombustionJ,0);
  var crank=EngineCoupling.Integrate(0,.01,4,null,68,0,10,4,0);
  Near(crank.CombustionJ,0);Near(crank.StarterJ-crank.LossJ,crank.ShaftDeltaJ);
  if(!(crank.Rpm>0 && crank.StarterJ>0)) throw new Exception("no starter work");
  double rpm=850,js=0,t=0,h=.01,lastMoving=0;const double rad=Math.PI/30;
  while(rpm>0&&t<5){
   var s=EngineCoupling.Integrate(rpm,h,4,null,0,11,10,4,0);
   if(s.Rpm==0)lastMoving=s.ThetaRad/(.5*rpm*rad);
   if(s.Rpm>=rpm||s.CombustionJ!=0)throw new Exception("free energy during coast");
   js+=s.LossJ+s.BrakeJ;Near(s.ResidualJ,0); t+=h;rpm=s.Rpm;
  }
  Near(rpm,0); Near(t-h+lastMoving,.22*850*rad/25);Near(js,.5*.22*Math.Pow(850*rad,2));
  var rest=EngineCoupling.Integrate(0,h,4,cmd,0,11,10,4,.25);
  Near(rest.Rpm+rest.CombustionJ+rest.BrakeJ+rest.LossJ,0);
  Bad(()=>EngineCoupling.Integrate(850,.01,4,null,0,0,10,4,-.01));
  Bad(()=>EngineCoupling.Integrate(850,.01,4,null,0,0,10,4,Double.PositiveInfinity));
  Bad(()=>EngineCoupling.Integrate(850,.01,Double.NaN,null,0,0,10,4,0));
  cmd.Angle=Double.NaN;Bad(()=>EngineCoupling.Integrate(850,.01,4,cmd,0,0,10,4,.25));
  Console.WriteLine("MODEL_ONLY C#: wet-gap {0:F9} J chemical/{1:F9} J shaft combustion; coast {2:F9} s/{3:F9} J, starter {4:F9} J",wet.ChemicalJ,wet.CombustionJ,t-h+lastMoving,js,crank.StarterJ);
 }
 }
}
