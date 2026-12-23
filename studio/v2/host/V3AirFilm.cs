using System;
namespace MotronicNative {
 // Narrow V3 port (source 0b9c1f33…); unmeasured geometry and X-tau remain MODEL_ONLY.
 internal static class V3AirFilm {
  const double P0=101325,R=287.05,Gamma=1.4,Displacement=.002494,Volume=.0042;
  static readonly double Critical=P0*Math.Pow(2/(Gamma+1),Gamma/(Gamma-1));
  internal const string Profile="MODEL_ONLY_V3_AIR_FILM",WithLg1Profile="MODEL_ONLY_V3_WITH_LG1_ACTUATION";
  internal struct Air {
   internal double ManifoldMassKg,PressurePa,ThrottleGs,IacGs,CylinderGs,MafGs,ResidualG;
   internal double FreshGs {get{return ThrottleGs+IacGs;}}
  }
  internal struct Film {
   internal double StoredG,DeliveredGs,ReleasedG,ResidualG,CylinderGs;
   internal double? SparkDeg;
  }
  static double Clamp(double x,double l,double h){return Math.Max(l,Math.Min(h,x));}
  // V3-only manual absorber: preserve the original <=50% characteristic and full-load endpoint.
  // Only the upper half is interpolated; this is a virtual stand setting, not OEM engine torque.
  internal static double ManualBrakeNm(double percent,double rpm){
   Data.Need(percent>=0&&percent<=100&&rpm>=0&&rpm<=6800,"Неверная нагрузка V3");
   const double halfGain=18.0,fullGain=58.0+50*1.55;
   double gain=halfGain+(fullGain-halfGain)*Math.Max(0,(percent-50)/50.0);
   return percent/100*gain*Math.Min(1,Math.Pow(rpm/900,1.2));
  }
  static double Flux(double p,double t){
   if(p>=P0)return 0;
   double ratio=Math.Max(Critical,p)/P0;
   return P0*Math.Sqrt(Math.Max(0,2*Gamma/((Gamma-1)*R*t)*(Math.Pow(ratio,2/Gamma)-Math.Pow(ratio,(Gamma+1)/Gamma))));
  }
  static double Cyl(double p,double rpm,double rt){
   double shape=.78+.18*Math.Exp(-.5*Math.Pow((rpm-4700)/1950,2))-.05*Math.Pow(Math.Max(0,(rpm-5800)/1700),1.4);
   double ve=Clamp(shape*(.80+.20*Clamp(p/P0,.15,1.05)),.42,.96);
   return Displacement*rpm/120*p/rt*ve;
  }
  internal static Air StepAir(Air? previous,double rpm,double pedal,double valve,double ambient,double ect,double dt){
   Data.Need(rpm>=0&&rpm<=6800&&pedal>=0&&pedal<=100&&valve>=0&&valve<=100&&ambient>=-30&&ambient<=100&&ect>=-40&&ect<=125&&dt>0&&dt<=.05,
    "Вне области расчёта V3");
   if(previous.HasValue){var last=previous.Value;
    Data.Need(last.ManifoldMassKg>0&&!Double.IsInfinity(last.ManifoldMassKg)&&last.MafGs>=0&&!Double.IsInfinity(last.MafGs),"V3_AIR_INVALID_HISTORY");
   }
   double t=ambient+273.15,rt=R*(t+.22*Math.Max(0,ect-ambient)),q=pedal/100;
   double a=1.6e-6+2.45e-3*(.24*q+.76*Math.Pow(q,2.10)),b=1.4e-6+3.8e-5*Math.Pow(valve/100,1.15);
   double old=previous.HasValue?previous.Value.ManifoldMassKg:P0*Volume/rt,mass=old,maf=previous.HasValue?previous.Value.MafGs:0;
   double intA=0,intB=0,intC=0,pressure=0;
   int n=(int)Math.Ceiling(dt/.001);double h=dt/n;
   for(int i=0;i<n;i++){
    // At/above ambient with a stationary shaft, the exact one-way inlet solution is
    // zero fresh flow. Bisecting an endpoint here made MAF respond to pedal at rest.
    // Do not zero existing sensor lag or a depressurized manifold's refill transient.
    double equalMass=P0*Volume/rt;
    if(rpm==0&&mass>=equalMass){
     pressure=mass==equalMass?P0:mass*rt/Volume;
     maf*=Math.Exp(-h/.025);continue;
    }
    double lo=0,hi=Math.Max(P0,mass*rt/Volume);
    for(int j=0;j<42;j++){
     double p=(lo+hi)/2;
     if(p*Volume/rt-mass-h*((a+b)*Flux(p,t)-Cyl(p,rpm,rt))>0)hi=p;else lo=p;
    }
    pressure=(lo+hi)/2;
    double flux=Flux(pressure,t),th=a*flux,bp=b*flux,cy=Cyl(pressure,rpm,rt);
    mass=pressure*Volume/rt;intA+=th*h;intB+=bp*h;intC+=cy*h;
    maf+=(1000*(th+bp)-maf)*(1-Math.Exp(-h/.025));
   }
   return new Air{ManifoldMassKg=mass,PressurePa=pressure,ThrottleGs=intA*1000/dt,IacGs=intB*1000/dt,
    CylinderGs=intC*1000/dt,MafGs=maf,ResidualG=1000*((mass-old)-(intA+intB-intC))};
  }
  // Inputs here are already qualified g/s and phase. Live V3 currently has neither.
  // The reservoir may evaporate after loss of a command, without reviving its fuel or spark authorization.
  internal static Film StepFilm(double old,double? deliveredGs,double? currentSpark,double ect,bool inducted,double dt){
   Data.Need(old>=0&&!Double.IsInfinity(old)&&(!deliveredGs.HasValue||deliveredGs.Value>=0&&!Double.IsInfinity(deliveredGs.Value))&&
    (!currentSpark.HasValue||!Double.IsNaN(currentSpark.Value)&&!Double.IsInfinity(currentSpark.Value))&&ect>=-40&&ect<=125&&dt>0&&dt<=.05,"Вне области расчёта плёнки V3");
   double x=Clamp(.48-.0028*ect,.14,.56),tau=Clamp(1.15*Math.Exp(-.028*(ect+10)),.14,1.40);
   double incoming=(deliveredGs??0)*dt;
   double deposition=(inducted?x:1)*incoming;
   double next=inducted?old*Math.Exp(-dt/tau)+(deposition/dt)*tau*(1-Math.Exp(-dt/tau)):old+deposition;
   double release=old+deposition-next,direct=incoming-deposition,charge=direct+release;
   return new Film{StoredG=next,DeliveredGs=deliveredGs??0,ReleasedG=release,CylinderGs=charge/dt,
    ResidualG=incoming-charge-(next-old),SparkDeg=deliveredGs.HasValue?currentSpark:null};
  }
 }

// Isolated V3 hypothesis; the same constants/three-node topology as thermalBalance.ts.
// No command, channel, sensor calibration or inference of heat from mere fuel availability.
internal struct V3ThermalBalance {
 internal const string Source="MODEL_THERMAL_3NODE_V1";
 internal double OutsideC,MetalC,CoolantC,RadiatorC,Thermostat,InitialJ,StoredDeltaJ,
  ReleasedFuelJ,CrankWorkJ,CombustionHeatJ,FrictionHeatJ,UnmodeledJ,OutsideJ,ResidualJ,RadiatorFlowW;
 internal bool Fan;
 static double Limit(double n){return Math.Max(0,Math.Min(1,n));}
 static bool Nonnegative(double n){return n>=0&&!Double.IsInfinity(n);}
 static double Stored(double metal,double coolant,double radiator){return 32000*metal+28000*coolant+8000*radiator;}
 internal static V3ThermalBalance Prepare(double coolant,double outside){
  Data.Need(coolant>=-40&&coolant<=110&&outside>=-40&&outside<=110,"Вне области теплового компонента");
  return new V3ThermalBalance{OutsideC=outside,MetalC=coolant,CoolantC=coolant,RadiatorC=outside,InitialJ=Stored(coolant,coolant,outside)};
 }
 // All energy arguments are joules for THIS interval (not watts or torque).
 // AirLimitedChemicalJ comes from a qualified model charge, and is not fully burned when ignition is absent.
 internal V3ThermalBalance Step(double rpm,double airLimitedChemicalJ,double crankCombustionJ,double frictionJ,double dt){
  Data.Need(Nonnegative(rpm)&&Nonnegative(airLimitedChemicalJ)&&Nonnegative(crankCombustionJ)&&Nonnegative(frictionJ)&&dt>0&&dt<=.1,"Вне области теплового шага");
  double released=crankCombustionJ>0?airLimitedChemicalJ:0;
  Data.Need(crankCombustionJ<=released,"Работа сгорания превышает химическую энергию модели");
  double ch=Math.Min(.5*released,released-crankCombustionJ),fh=.5*frictionJ,flow=Limit(rpm/850);
  var n=this;
  n.Thermostat=Thermostat+(Limit((CoolantC-80)/14)-Thermostat)*(1-Math.Exp(-dt/4));
  n.Fan=Fan?CoolantC>91:CoolantC>=94;
  double metalCool=(24+100*flow)*(MetalC-CoolantC)*dt;
  n.RadiatorFlowW=(1+180*flow*n.Thermostat)*(CoolantC-RadiatorC);
  double coolRad=n.RadiatorFlowW*dt,metalOut=(5+1.5*flow)*(MetalC-OutsideC)*dt,
   coolOut=2*(CoolantC-OutsideC)*dt,radOut=(10+52*flow+(n.Fan?42:0))*(RadiatorC-OutsideC)*dt;
  n.MetalC+=(.76*ch+fh-metalCool-metalOut)/32000;
  n.CoolantC+=(.24*ch+metalCool-coolRad-coolOut)/28000;
  n.RadiatorC+=(coolRad-radOut)/8000;
  n.OutsideJ+=metalOut+coolOut+radOut;n.CombustionHeatJ+=ch;n.FrictionHeatJ+=fh;
  n.ReleasedFuelJ+=released;n.CrankWorkJ+=crankCombustionJ;n.UnmodeledJ+=released-ch-crankCombustionJ;
  n.StoredDeltaJ=Stored(n.MetalC,n.CoolantC,n.RadiatorC)-n.InitialJ;
  n.ResidualJ=n.StoredDeltaJ-(n.CombustionHeatJ+n.FrictionHeatJ-n.OutsideJ);
  return n;
 }
}
}
