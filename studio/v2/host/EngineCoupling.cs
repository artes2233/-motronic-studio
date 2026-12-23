using System;

namespace MotronicNative {
internal sealed class EngineCoupling {
 readonly string run;
 readonly bool geometric,airFilmOnly,v3WithLg1;
 long consumed=-1;
 double? anchorGs,anchorPerCycleG;
 int anchorRaw;
 internal EngineCoupling(string runId,bool geometricStart=false,bool v3AirFilmOnly=false,bool v3Lg1=false){Data.Need(!String.IsNullOrEmpty(runId),"Нет идентификатора виртуального сеанса");run=runId;geometric=geometricStart;airFilmOnly=v3AirFilmOnly;v3WithLg1=v3Lg1;}
 internal sealed class Input {
  internal long FromSlot,NativeStart,Observed;
  internal int? Raw,AnchorRaw,AngleRaw;
  internal double? FuelGs,Angle,FuelPerCycleGrams;
  internal bool Geometric,V3,V3WithLg1;
  internal double AtRpm(double rpm){return FuelPerCycleGrams.HasValue?FuelPerCycleGrams.Value*rpm*6/120:FuelGs??0;}
  internal string State="NO_CONTIGUOUS_WINDOW";
  internal object Evidence(string run,long slot,long inputTick,long rpm,int[] adc,double? manifoldKPa=null,double? cylinderGs=null,double? modelFuelCapacityGs=null){
   return new{schema="studio-v2-engine-coupling/v1",source="PARAMETERIZED_B25_VIRTUAL_PLANT",run=run,slot=slot,
    consumedSlot=FromSlot<0?(long?)null:FromSlot,nativeInputTick=inputTick,nativeSourceStart=FromSlot<0?(long?)null:NativeStart,
    acceptedNativeTick=Raw.HasValue?(long?)Observed:null,rawFuel=Raw,anchorRaw=AnchorRaw,angleRaw=AngleRaw,
    state=State,assumedFuelGs=FuelGs,assumedAngleDeg=Angle,modelRpmMilli=rpm,modelAdc=adc,
    calibration=V3WithLg1?V3AirFilm.WithLg1Profile:V3?V3AirFilm.Profile:Geometric?"LAB_GEOMETRIC_START_LG1":"UNVERIFIED_RELATIVE_FLOW",assumedFuelPerCycleG=FuelPerCycleGrams,
    manifoldKPa=manifoldKPa,cylinderAirGs=cylinderGs,modelFuelCapacityGs=modelFuelCapacityGs,
    grossAfrHypothesis=manifoldKPa.HasValue&&cylinderGs.HasValue&&modelFuelCapacityGs.HasValue&&modelFuelCapacityGs.Value>0?(double?)(cylinderGs.Value/modelFuelCapacityGs.Value):null};
  }
 }
 internal Input Next(string runId,long slot,long start,LogicalIoWindowReceipt j,int? angleRaw,double priorAirGs,double priorRpm=0){
  var r=new Input{FromSlot=-1,Geometric=geometric,V3=airFilmOnly,V3WithLg1=v3WithLg1};
  if(!String.Equals(run,runId,StringComparison.Ordinal)||j==null||slot<1||j.Slot!=slot-1||j.Slot<=consumed||
     j.End!=start||j.Start<0||j.End<=j.Start||j.End-j.Start>MapClock.NativeSlotTicks+199)return r;
  consumed=j.Slot;r.FromSlot=j.Slot;r.NativeStart=j.Start;
  if(j.FuelAccepted==0){r.State="FUEL_UNOBSERVED";return r;}
  r.Observed=j.LastAckObserved;r.Raw=j.LastFuelWord;
  if(airFilmOnly){r.State="CALIBRATION_REQUIRED";return r;} // No AE conversion and no RAW-to-mass in V3.
  bool phaseObserved=angleRaw.HasValue&&angleRaw.Value>=0&&angleRaw.Value<=255&&j.Hso0Fall>0;
  double theta=phaseObserved?78-.75*angleRaw.Value:0;
  bool phaseQualified=phaseObserved&&theta>=-25&&theta<=55;
  // Only the experimental V3/LG1 uses a complete combustion hypothesis to seed its model scale.
  // A fuel-only startup receipt is observable, but it cannot set the reference for a later phased dose.
  if(v3WithLg1&&!anchorGs.HasValue&&!phaseQualified){
   r.State=phaseObserved?"ANGLE_OUTSIDE_MODEL":"SPARK_HYPOTHESIS_UNAVAILABLE";
   if(phaseObserved)r.AngleRaw=angleRaw;
   return r;
  }
  var cycleRate=priorRpm*6/120;
  if(!anchorGs.HasValue&&j.LastFuelWord>0&&priorAirGs>=.3&&priorAirGs<300&&(!geometric||cycleRate>0)){
   // Hypothesis: anchor under lean illustrative mass-flow reference, not injector time.
   anchorGs=.84*priorAirGs/14.7;anchorRaw=j.LastFuelWord;
   if(geometric)anchorPerCycleG=anchorGs.Value/cycleRate;
  }
  if(!anchorGs.HasValue){r.State="NO_FUEL_ANCHOR";return r;}
  r.AnchorRaw=anchorRaw;
  // Only inside characterized numerical scale of this experiment. No saturating or latching old input.
  var ratio=(double)j.LastFuelWord/anchorRaw;
  if(ratio>4){r.State="FUEL_RATIO_OUTSIDE_MODEL";return r;}
  r.FuelPerCycleGrams=anchorPerCycleG*ratio;
  r.FuelGs=r.FuelPerCycleGrams.HasValue?r.FuelPerCycleGrams.Value*cycleRate:anchorGs.Value*ratio;
  if(!phaseObserved){r.State="SPARK_HYPOTHESIS_UNAVAILABLE";return r;}
  // AE is a diagnostic angle code, NOT a timestamp or guaranteed spark. The gate is also a hypothesis.
  r.AngleRaw=angleRaw;
  if(!phaseQualified){r.State="ANGLE_OUTSIDE_MODEL";return r;}
  r.Angle=theta;r.State="ACTIVE_HYPOTHESIS";return r;
 }
 // Numerical counterpart of the Studio balance, explicit hypothesis coefficients.
 internal struct Result {internal double Rpm,Nm,AirLimitedGs,ChemicalJ,CombustionJ,ThetaRad,StarterJ,BrakeJ,LossJ,ShaftDeltaJ,ResidualJ;}
 static bool FiniteNonnegative(double n){return n>=0&&!Double.IsInfinity(n);}
 internal static Result Integrate(double rpm,double dt,double air,Input cmd,double start,double brake,double friction,double pumping,double? conditionedFuelGs=null){
  Data.Need(FiniteNonnegative(rpm)&&dt>0&&dt<=.1&&FiniteNonnegative(air)&&FiniteNonnegative(start)&&FiniteNonnegative(brake)&&FiniteNonnegative(friction)&&FiniteNonnegative(pumping),"Вне области модели момента");
  const double inertia=.22,eta=.32,rad=Math.PI/30;
  // Cylinder charge is a mass/energy input independent of ignition permission.
  // A wet film may release fuel when the current command/phase is missing.
  double w=rpm*rad,fuel=conditionedFuelGs??(cmd==null?0:cmd.AtRpm(rpm));
  Data.Need(FiniteNonnegative(fuel),"Неверная масса топлива модели");
  Data.Need(cmd==null||!cmd.Angle.HasValue||(!Double.IsNaN(cmd.Angle.Value)&&!Double.IsInfinity(cmd.Angle.Value)),"Неверная фаза модели");
  bool burn=w>0&&cmd!=null&&cmd.State=="ACTIVE_HYPOTHESIS"&&cmd.Angle.HasValue;
  double burned=burn?Math.Min(fuel,air/14.7):0,power=burn?burned*43000*eta*Math.Exp(-.5*Math.Pow((cmd.Angle.Value-20)/35,2)):0;
  double ext=start-brake-friction-pumping,k=dt/(2*inertia),a=w+k*ext,root=Math.Sqrt(a*a+4*k*power);
  double mid=power==0?Math.Max(0,a):a>=0?(a+root)/2:2*k*power/(root-a);
  double nm=power>0&&mid>0?Math.Min(320,power/mid):0,net=ext+nm,w1=w+net*dt/inertia,t=dt;
  if(w1<0){
   nm=w>0?Math.Min(320,power/(w/2)):0;net=ext+nm;t=w>0&&net<0?Math.Min(dt,-w*inertia/net):0;w1=0;
  }
  double theta=(w+w1)/2*t;
  double combustionJ=nm*theta,starterJ=start*theta,brakeJ=brake*theta,lossJ=(friction+pumping)*theta;
  double shaftJ=.5*inertia*(w1*w1-w*w);
  return new Result{Rpm=w1/rad,Nm=nm,AirLimitedGs=burned,ChemicalJ=fuel*43000*dt,CombustionJ=combustionJ,
   ThetaRad=theta,StarterJ=starterJ,BrakeJ=brakeJ,LossJ=lossJ,ShaftDeltaJ=shaftJ,
   ResidualJ=combustionJ+starterJ-brakeJ-lossJ-shaftJ};
 }
}
}
