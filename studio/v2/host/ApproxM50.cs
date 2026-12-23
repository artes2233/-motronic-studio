using System;
using System.Collections.Generic;
using System.Linq;

namespace MotronicNative {
internal sealed class ApproxM50 : IM50Plant {
 // Same warm illustrative Workbench model used by the independent Linux acceptance.
 // None of the internal Ti, lambda, idle actuator or fuel-cut estimates is an ECU output.
 internal const string UpstreamSha="4e99909f7adb90b305fbcc6de963439c8bc7df7b49d828e93d1b7d7c24299532";
 public double Rpm {get;private set;} public double Ect{get;private set;}
 public double Airflow{get;private set;} public double Torque{get;private set;}
 internal double Ambient=20, Tps, MAFv=1.90, Ubatt=12.6, O2=.45, Afr=14.7, Iacv=75, Injector, Spark=10, Dwell=2.9,Time,IdleIntegral,Trim=1;
 internal double TpsV {get{return ModelThrottle.Voltage(Tps);}}
 // External thermal boundary, not the air-temperature sensor. Default scenario: +20 C.
 internal double ThermalOutsideC=20;
 internal V3ThermalBalance? ThermalComponent;
 // Only the explicitly selected V3 x LG1 experiment can activate this for a continuous session.
 internal void ConfigureV3ThermalExperiment(bool frost){
  if(!V3WithLg1)return;
  Data.Need(V3Model&&UncalibratedCoupling&&GeometricStart&&!ThermalComponent.HasValue&&Time==0,"Неверный старт теплового опыта V3 × LG1");
  EnableThermalComponent(frost?FrostLabTemperatureC:20);
 }
 internal void EnableThermalComponent(double surroundingC){
  Data.Need(V3Model&&UncalibratedCoupling,"Тепловой компонент требует модель V3");ThermalComponent=V3ThermalBalance.Prepare(Ect,surroundingC);ThermalOutsideC=surroundingC;
 }
 internal bool Fan,FuelCut,Running;internal bool Ignition=true,Starter=false;
 internal double Load=11;
 internal int HoldRpm; // 0 selects the original manual brake curve
 internal double BrakeNm;
 // Optional paired-VM experiment. Ratio is dimensionless, never a conversion of 6040 to ms.
 internal double FuelScale=1;
 internal bool FuelExperiment;
 internal bool UncalibratedCoupling,GeometricStart,V3Model,V3WithLg1;
 internal V3AirFilm.Air? V3Air;
 internal V3AirFilm.Film V3Film;
 internal object V3View(){
  if(!V3Model||!V3Air.HasValue)return null;var a=V3Air.Value;
  return new{source=V3WithLg1?V3AirFilm.WithLg1Profile:V3AirFilm.Profile,
   thermal=ThermalComponent.HasValue?(object)new{source=V3ThermalBalance.Source,meaning="PARAMETERIZED_MODEL_NOT_ECU",
    coolantC=ThermalComponent.Value.CoolantC,metalC=ThermalComponent.Value.MetalC,radiatorC=ThermalComponent.Value.RadiatorC,
    outsideC=ThermalComponent.Value.OutsideC,iatC=Ambient,residualJ=ThermalComponent.Value.ResidualJ,
    combustionHeatJ=ThermalComponent.Value.CombustionHeatJ,frictionHeatJ=ThermalComponent.Value.FrictionHeatJ}:null,
   fuelCalibration=V3WithLg1?"LG1_HYPOTHESIS_NOT_CALIBRATION":"UNAVAILABLE",
   combustionAuthorized=V3WithLg1&&V3Film.SparkDeg.HasValue,pressureKPa=a.PressurePa/1000,
   throttleGs=a.ThrottleGs,iacGs=a.IacGs,airInGs=a.FreshGs,mafFilteredGs=a.MafGs,cylinderGs=a.CylinderGs,
   filmStoredG=V3Film.StoredG,cylinderFuelGs=V3Film.CylinderGs,modelDeliveredFuelGs=V3Film.DeliveredGs,filmMassResidualG=V3Film.ResidualG,airMassResidualG=a.ResidualG};
 }
 internal double? ManifoldPa;
 internal double CylinderAirflow{get;private set;}
 internal double ModelFuelCapacityGs{get;private set;}
 internal EngineCoupling.Input CoupledActuation;
 internal EngineCoupling.Result LastCoupledStep;
 internal double CoupledFuelGs {get{return CoupledActuation!=null&&CoupledActuation.FuelGs.HasValue?CoupledActuation.FuelGs.Value:0;}}

 internal ApproxM50 Fork(){return (ApproxM50)MemberwiseClone();} // ntc is immutable

 // These are illustrative plant flows in g/s, not ECU measurements.
 internal double ThrottleAirflow{get;private set;}
 internal double IacAirflow{get;private set;}
 internal string IdleControl{get;private set;}
 internal int IacHypothesis; // 0 = legacy plant, +/- = unconfirmed HSO3-HSO2 polarity
 double? iacBalance;
 internal void SetIacLogic(double hso2High,double hso3High){
  Data.Need(hso2High>=0&&hso2High<=1&&hso3High>=0&&hso3High<=1,"Неверные доли РХХ VM");
  iacBalance=hso3High-hso2High;
 }
 readonly int[] ntc;
 internal ApproxM50(int[] table){ntc=(int[])table.Clone();Rpm=900;Ect=82;}
 static double Clamp(double v,double a,double b){return Math.Max(a,Math.Min(b,v));}
 public void Set(int pedal,int intake){Data.Need(pedal>=0&&pedal<=100&&intake>=0&&intake<=50,"Вне модельных границ");Tps=pedal;Ambient=intake;}
 internal void Step(double dt,double? verifiedSpark,V3ColdIac.Command? coldIdle=null){
  dt=Clamp(dt,.001,.1);Time+=dt;Running=Ignition&&Rpm>350;
  double warm=Clamp((Ect-10)/60.0,0,1), target=1150*(1-warm)+850*warm, baseIacv=68*(1-warm)+28*warm,kick=0;
  bool useVmIac=IacHypothesis!=0&&iacBalance.HasValue&&Running&&Tps<3&&Ect>=75&&Ect<=95;
  IdleControl=useVmIac?"VM_LOGIC_EXPERIMENT":IacHypothesis==0?"MODEL_LEGACY":"MODEL_FALLBACK";
  if(coldIdle.HasValue&&!Starter&&Ect>=-30&&Ect<75&&Running&&Tps<3){
   Data.Need(V3Model&&V3WithLg1&&GeometricStart&&UncalibratedCoupling&&HoldRpm==0,
    "Команда холодного РХХ не соответствует опыту V3/LG1");
   Iacv+=(coldIdle.Value.Opening-Iacv)*(1-Math.Exp(-dt/V3ColdIac.ApertureLagS));IdleControl=V3ColdIac.ActiveLabel;
  }else if(useVmIac){
   // Offset .2896 is a reference from a fixed-input VM trace, not an OEM calibration.
   double desired=Clamp(.5+IacHypothesis*.85*(iacBalance.Value-.2896),0,1)*100;
   Iacv+=(desired-Iacv)*(1-Math.Exp(-dt/.18));
  } else if(!UncalibratedCoupling&&Running&&Tps<3){
   double err=target-Rpm;IdleIntegral=Clamp(IdleIntegral+err*.28*dt,-25,62);
   double anti=Rpm<680?35:Rpm<760?16:0;
   Iacv=Clamp(baseIacv+err*.14+IdleIntegral+anti,12,98);kick=Clamp(err*.045,-4,14);
  } else Iacv=Clamp(baseIacv+(Tps>25?12:0),12,98);
  // Pumping follows physical rotation even after the model's "running" label clears.
  // This applies only to LG1; existing default and relative-flow profiles remain unchanged.
  double rpmEff=GeometricStart?Rpm:Math.Max(Rpm,Starter?180:0),ve=.72+.16*Math.Min(1,rpmEff/4200)-.06*Math.Max(0,(rpmEff-5200)/1300);
  double flowFactor=.0020*rpmEff*ve*16,alpha=Math.Min(1,dt*10);
  // Both paths start downstream of the meter and go into the manifold. The baseline .06
  // is retained as measured-path model bleed (not a calibrated leak or a new flow).
  if(V3Model){
   var v3Charge=V3AirFilm.StepAir(V3Air,Rpm,Tps,Iacv,Ambient,Ect,dt);
   V3Air=v3Charge;ManifoldPa=v3Charge.PressurePa;ThrottleAirflow=v3Charge.ThrottleGs;IacAirflow=v3Charge.IacGs;CylinderAirflow=v3Charge.CylinderGs;
   var current=V3WithLg1?CoupledActuation:null;
   double? delivered=current!=null&&current.FuelGs.HasValue?(double?)current.AtRpm(Rpm):null;
   double? phase=current!=null&&current.State=="ACTIVE_HYPOTHESIS"?current.Angle:null;
   V3Film=V3AirFilm.StepFilm(V3Film.StoredG,delivered,phase,Ect,CylinderAirflow>0,dt);
  }else if(GeometricStart){
   var charge=GeometricCharge.Integrate(ManifoldPa,Rpm,Ambient,Tps,Iacv,dt);
   ManifoldPa=charge.PressurePa;ThrottleAirflow=charge.ThrottleGs;IacAirflow=charge.BypassGs;CylinderAirflow=charge.CylinderGs;
  }else if(Running||Starter){
   ThrottleAirflow+=(flowFactor*(.06+.94*.76*Math.Pow(Tps/100.0,1.35))-ThrottleAirflow)*alpha;
   IacAirflow+=(flowFactor*.94*.24*(Iacv/100.0)-IacAirflow)*alpha;
  } else ThrottleAirflow=IacAirflow=0;
  Airflow=ThrottleAirflow+IacAirflow;
  if(!GeometricStart&&!V3Model)CylinderAirflow=Airflow;
  // Reuse Studio's virtual voltage curve; the supplied XDF RAW/flow scale is not assumed.
  double mafBasis=V3Model&&V3Air.HasValue?V3Air.Value.MafGs:Airflow;
  MAFv=mafBasis>0?Clamp(1.90+.215*Math.Pow(mafBasis,.515),1.90,5.05):1.90;
  Spark=Clamp(9+Rpm/6500.0*24-Tps/100.0*6+(1-warm)*3+kick,4,40);
  if(verifiedSpark.HasValue){Data.Need(verifiedSpark.Value>=4&&verifiedSpark.Value<=45,"УОЗ вне доказанного модельного диапазона");Spark=verifiedSpark.Value;}
  Dwell=Clamp(2.7+(13.2-Ubatt)*.38,1.8,4.8);
  FuelCut=!Ignition||(Running&&Tps<2&&Rpm>1800)||Rpm>=6500||(!Running&&!Starter);
  double cold=1+.42*(1-warm),wot=1+(Tps>75?.14:0), airCyl=rpmEff>1?Airflow/Math.Max(rpmEff/120.0*6,1):0;
  if(!GeometricStart){
   if(FuelCut){Injector=0;Afr=Running?22:14.7;}
   else {
   double targetAfr=14.7/Math.Max(.7,cold*wot*Trim);
   if(FuelExperiment){
    Data.Need(FuelScale>=.8&&FuelScale<=1.2,"Коэффициент топлива вне диапазона");
    targetAfr/=FuelScale;
   }
   Injector=Clamp((airCyl/targetAfr/(190.2*.745/60))*1000+.72+(13.8-Ubatt)*.08,1.2,24);
   Afr+=(Clamp(targetAfr,11,18.5)-Afr)*Math.Min(1,dt*6);
   }
  }
  if(UncalibratedCoupling){
   // LG1 directly integrates the geometric hypothesis; the existing relative-flow profile retains its baseline calculation.
   // No conversion into injector duration.
   Injector=0;
   ModelFuelCapacityGs=V3Model?V3Film.CylinderGs:CoupledActuation==null?0:CoupledActuation.AtRpm(Rpm);
   double ratio=ModelFuelCapacityGs>0?CylinderAirflow/ModelFuelCapacityGs:24;
   Afr+= (Clamp(ratio,8,24)-Afr)*Math.Min(1,dt*6);
   if((!V3Model||V3WithLg1)&&CoupledActuation!=null&&CoupledActuation.Angle.HasValue)Spark=CoupledActuation.Angle.Value;
  }
  var regulate=!UncalibratedCoupling&&Running&&!FuelCut&&Ect>50&&Tps<75;
  double o2Target;
  if(V3Model&&(!V3WithLg1||!V3Film.SparkDeg.HasValue))o2Target=.45; // Unknown mixture/phase is not a lambda measurement.
  else if(UncalibratedCoupling)o2Target=CoupledActuation!=null&&CoupledActuation.Angle.HasValue&&ModelFuelCapacityGs>0?
    Clamp(.49+.39*Math.Tanh((14.7-Afr)*2.7),.07,.88):.07;
  else if(FuelCut)o2Target=.07;
  else if(regulate){
   double hz=Clamp(.55+(Rpm-800)/3000,.55,2),dither=.28*Math.Sin(2*Math.PI*hz*Time);
   o2Target=.49+.39*Math.Tanh((14.7-(Afr+dither))*5.8);Trim=Clamp(Trim+(.45-O2)*.04*dt,.85,1.15);
  } else if(Tps>=75&&Running)o2Target=.88;
  else if(Running)o2Target=Afr<14.2?.72:.52;
  else o2Target=.45;
  O2+=(o2Target-O2)*Math.Min(1,dt*(regulate||FuelCut?12:6));
  double a=(Spark-24)/45,eff=Math.Max(.65,1-a*a)+(!useVmIac&&Running&&Tps<3&&Rpm<target-40?.14:0);
  Torque=FuelCut?0:Math.Min(245,(Airflow*5.2+8.5)*eff);
  if(FuelExperiment&&!FuelCut&&Running){
   // Research assumption: estimated fuel flow (g/s), LHV 43 kJ/g, indicated efficiency ceiling .45.
   // Baseline and experiment share this bound. Enrichment has diminishing returns near lambda 0.86.
   double fuel=Airflow/Math.Max(1,Afr),energyTorque=.45*43000*fuel/Math.Max(1,Rpm*Math.PI/30);
   double mixture=Clamp(1-.014*(Afr-12.65)*(Afr-12.65),.45,1);
   Torque=Math.Min(energyTorque,Torque*mixture);
  }
  double starter=Starter&&Rpm<550?68:0,fric=8+.016*Rpm;
  double drag=V3Model?V3AirFilm.ManualBrakeNm(Load,Rpm):Load/100.0*(Load<=50?18:58+(Load-50)*1.55)*Math.Min(1,Math.Pow(Rpm/900,1.2));
  // Absorption-only dyno. From I*d(omega)/dt = drive - brake, solve for
  // the smallest brake torque limiting approach speed to error / 80 ms.
  // A lowered setpoint requests deceleration, bounded by brake capacity.
  if(HoldRpm!=0){
   double accelTorque=(HoldRpm-Rpm)*(2*3.14159265/60)*.22/Math.Max(.08,dt);
   drag=Clamp(starter+Torque-fric-accelTorque,0,320);
  }
  BrakeNm=drag;
  double priorRpm=Rpm,omega=Rpm*(2*3.14159265/60);
  if(UncalibratedCoupling){
   Data.Need(HoldRpm==0,"Сценарий двигателя требует свободных оборотов");
   LastCoupledStep=EngineCoupling.Integrate(Rpm,dt,CylinderAirflow,V3Model&&!V3Film.SparkDeg.HasValue?null:CoupledActuation,starter,drag,6+.013*Rpm,(2+.003*Rpm)*(1-.7*Tps/100),V3Model?(double?)V3Film.CylinderGs:null);
   Rpm=LastCoupledStep.Rpm;Torque=LastCoupledStep.Nm;
  }else {omega+=(starter+Torque-fric-drag)/.22*dt;Rpm=Clamp(omega*(60/(2*3.14159265)),0,6800);}
  if(Ect>=97)Fan=true;else if(Ect<=91)Fan=false;
  bool fired=UncalibratedCoupling?LastCoupledStep.CombustionJ>0:(Running&&!FuelCut&&Torque>0);
  double heat=fired?.18+Airflow*.018:0;
  double tstat=Ect>=88?1:Ect<82?.35:.35+.65*(Ect-82)/6;
  double nextEct=Ect+(heat-(Fan?.028:.0085)*tstat*(Ect-ThermalOutsideC))*dt;
  // No jump from cold coolant to warm intake. Keep existing allowed operating range.
  if(ThermalComponent.HasValue){
   var z=LastCoupledStep;
   // Friction alone here: pumping, absorber, starter work are NOT all heat into coolant.
   ThermalComponent=ThermalComponent.Value.Step(Rpm,z.AirLimitedGs*43000*dt,z.CombustionJ,(6+.013*priorRpm)*z.ThetaRad,dt);
   Ect=ThermalComponent.Value.CoolantC;Fan=ThermalComponent.Value.Fan;
  }else Ect=Clamp(nextEct,frostLabThermal?FrostLabTemperatureC:0,122);
  double v=Starter&&Rpm<450?10.1:Rpm>650?14-(Fan?.35:0):12.6;
  Ubatt+=(v-Ubatt)*Math.Min(1,dt*8);
 }
 internal const int FrostLabTemperatureC=-20,FrostLabIntakeControlC=20;
 bool frostLabThermal;
 internal void ResetFrostLab(int intake){
  Data.Need(intake==FrostLabTemperatureC||intake==FrostLabIntakeControlC,"Недопустимый контроль лаборатории");
  Data.Need(ntc.Length==1024&&ntc.Contains(FrostLabTemperatureC),"Проверенная шкала не содержит точки лабораторного мороза");
  ResetStationaryCore(FrostLabTemperatureC);frostLabThermal=true;ThermalOutsideC=intake;Ambient=intake;Tps=0;
 }
 internal void ResetStationary(int ect){Data.Need(ect>=0&&ect<=100,"Температура вне модели");ResetStationaryCore(ect);}
 void ResetStationaryCore(int ect){ThermalComponent=null;ThermalOutsideC=20;frostLabThermal=false;Rpm=0;Ect=ect;Starter=false;Running=false;Ignition=true;iacBalance=null;ManifoldPa=null;V3Air=null;V3Film=new V3AirFilm.Film();ThrottleAirflow=IacAirflow=Airflow=CylinderAirflow=ModelFuelCapacityGs=0;}
 public int[] SnapshotRaw(double? spark){for(int k=0;k<25;k++)Step(.01,spark);return RawNow();}
 internal int[] RawNow(){return new[]{Volts(MAFv,.003175,1.899),Volts(TpsV,.005,0),Volts(Ubatt,.017025,0),Volts(O2,.00125,0),Temperature(Ambient),Temperature(Ect)};
 }
 int Temperature(double v){
  var q=Math.Round(v);int idx=300;double best=Double.MaxValue;
  for(int k=0;k<ntc.Length;k++){double d=Math.Abs(q-ntc[k]);if(d<best){idx=k;best=d;}}
  return idx;
 }
 static int Volts(double v,double scale,double offset){return (int)Clamp(Math.Round((v-offset)/scale),0,1023);}
}
internal interface IM50Plant {
 double Rpm {get;} double Ect {get;} double Airflow {get;} double Torque {get;}
 void Set(int pedal,int intake);
 int[] SnapshotRaw(double? spark);
}
}
