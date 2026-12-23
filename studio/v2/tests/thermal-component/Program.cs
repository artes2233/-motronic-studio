using System;
using System.IO;
using System.Linq;
using System.Globalization;
namespace MotronicNative {
internal static class Data {internal static void Need(bool ok,string why){if(!ok)throw new InvalidDataException(why);}}
internal static class ThermalComponentTest {
 static int[] Table(){return Enumerable.Range(0,1024).Select(i=>160-i/4).ToArray();}
 static void Ok(bool b,string m){if(!b)throw new Exception(m);}
 static void Near(double a,double b,double tol=1e-7){Ok(Math.Abs(a-b)<=tol,a+" != "+b);}
 static void Main(){
  CultureInfo.CurrentCulture=CultureInfo.InvariantCulture;
  var mixed=new ApproxM50(Table());mixed.ResetStationary(0);mixed.Set(0,50);mixed.Step(.01,null);
  var mild=new ApproxM50(Table());mild.ResetStationary(0);mild.Set(0,0);mild.Step(.01,null);
  Near(mixed.Ect,mild.Ect);Ok(mixed.Ect>0&&mixed.Ect<.01,"instantaneous ECT rise"); Near(mixed.Ambient,50);Near(mild.Ambient,0);
  // Same profile-start selection as the continuous host. No firmware read or fake actuator is required here.
  var legacy=new ApproxM50(Table());legacy.ResetStationary(82);legacy.ConfigureV3ThermalExperiment(false);Ok(!legacy.ThermalComponent.HasValue,"unsolicited heat mode");
  var strict=new ApproxM50(Table()){GeometricStart=true,V3Model=true,UncalibratedCoupling=true};
  strict.ResetFrostLab(20);strict.ConfigureV3ThermalExperiment(true);Ok(!strict.ThermalComponent.HasValue,"strict must not acquire LG1 experiment");
  var integrated=new ApproxM50(Table()){GeometricStart=true,V3Model=true,UncalibratedCoupling=true,V3WithLg1=true,IacHypothesis=1};
  integrated.ResetFrostLab(20);integrated.ConfigureV3ThermalExperiment(true);
  Near(integrated.Ect,-20);Near(integrated.Ambient,20);Near(integrated.ThermalComponent.Value.OutsideC,-20);
  bool twice=false;try{integrated.ConfigureV3ThermalExperiment(true);}catch(InvalidDataException){twice=true;}Ok(twice,"session silently reseeded");
  integrated.Starter=true;for(int i=0;i<200;i++)integrated.Step(.01,null);integrated.Starter=false;for(int i=0;i<250;i++)integrated.Step(.01,null);
  Near(integrated.Rpm,0);Near(integrated.ThermalComponent.Value.CombustionHeatJ,0);Near(integrated.ThermalComponent.Value.ResidualJ,0,1e-6);
  Ok(integrated.IdleControl=="MODEL_FALLBACK","cold winding gate changed");
  Ok(integrated.Ect< -19.9&&integrated.ThermalComponent.Value.FrictionHeatJ>0,"unrelated intake overwrote coolant");
  var fork=integrated.Fork();fork.Set(0,45);fork.Step(.01,null);Near(integrated.Ambient,20);Near(integrated.ThermalComponent.Value.OutsideC,-20);
  integrated.ResetStationary(82);Ok(!integrated.ThermalComponent.HasValue,"old thermal state survived prepare");
  // Stand already supports frost; here no guest or ROM is provided. Do not supply fictitious fuel/phase to 'make it start'.
  var p=new ApproxM50(Table()){V3Model=true,UncalibratedCoupling=true,IacHypothesis=1};
  p.ResetFrostLab(-20);p.EnableThermalComponent(-20);p.Starter=true;
  for(int i=0;i<200;i++)p.Step(.01,null);
  double crankRpm=p.Rpm;Ok(crankRpm>0,"starter not rotating");p.Starter=false;
  for(int i=0;i<1000;i++)p.Step(.01,null);
  var ca=p.ThermalComponent.Value;Near(ca.CombustionHeatJ,0);Near(ca.ReleasedFuelJ,0);
  Ok(ca.FrictionHeatJ>0,"missing starter friction");Near(ca.ResidualJ,0,1e-6);Near(p.Rpm,0);Ok(p.IdleControl=="MODEL_FALLBACK","false OЕ idle control");
  // Change only the intake at rest. Screen IAT and three thermal nodes must not collapse onto one temperature.
  var saved=p.Fork();saved.Set(0,45);
  for(int i=0;i<300;i++){saved.Step(.01,null);p.Step(.01,null);}
  Near(saved.Ect,p.Ect);Near(saved.ThermalComponent.Value.MetalC,p.ThermalComponent.Value.MetalC);
  Near(saved.ThermalComponent.Value.OutsideC,-20);Near(saved.Ambient,45);Near(p.Ambient,-20);
  // Analytical isolated source at uniform temperature, first step, no inter-node gradients.
  var v=V3ThermalBalance.Prepare(20,20).Step(700,1000,320,30,.01);
  Near((v.MetalC-20)*32000,395);Near((v.CoolantC-20)*28000,120);
  Near(v.StoredDeltaJ,515);Near(v.ReleasedFuelJ,v.CrankWorkJ+v.CombustionHeatJ+v.UnmodeledJ);
  var blank=V3ThermalBalance.Prepare(20,20).Step(700,1000,0,0,.01);
  Near(blank.CombustionHeatJ,0);Near(blank.StoredDeltaJ,0);
  bool bad=false;try{v.Step(700,0,.00000001,0,.01);}catch(InvalidDataException){bad=true;}
  Ok(bad,"zero fuel, positive combustion work");bad=false;try{v.Step(700,1,2,0,.01);}catch(InvalidDataException){bad=true;}
  Ok(bad,"energy creation");
  // Different wet-node temperatures, no chemical source, check heat soak, thermostat lag, fan and final approach.
  var hot=V3ThermalBalance.Prepare(96,20);hot.MetalC=108;hot.InitialJ+=12*32000;
  var first=hot.Step(0,0,0,0,.05);Ok(first.Thermostat>0&&first.Thermostat<.02&&first.Fan,"fan/valve");
  Ok(first.CoolantC>96&&first.MetalC<108,"missing soak");var h=first;
  for(int i=0;i<90000;i++)h=h.Step(0,0,0,0,.05);
  Ok(!h.Fan&&h.Thermostat<.2&&h.CoolantC<first.CoolantC&&h.CoolantC>20,"cooldown");
  Near(h.ResidualJ,0,1e-5);Near(h.CombustionHeatJ,0);
  Console.WriteLine("MODEL C#: prepared 0/IAT+50 after 10 ms {0:F9} C; strict frost no fuel/phase: cranking {1:F5} rpm, stopped {2:F3} rpm, friction heat {3:F6} J, combustion heat {4:F4} J, RXX {5}",mixed.Ect,crankRpm,p.Rpm,ca.FrictionHeatJ,ca.CombustionHeatJ,p.IdleControl);
  Console.WriteLine("MODEL C#: 515 J input; heat soak {0:F9}, after 4500.05 s {1:F9} C, residual {2:G5} J",first.CoolantC,h.CoolantC,h.ResidualJ);
 }
}
}
