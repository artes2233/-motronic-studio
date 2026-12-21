using System;
using System.Globalization;

namespace MotronicNative {
// Immutable admission parameters for the existing stock virtual model only.
internal sealed class B25Prestart {
 internal const int DefaultCoolantC=82, DefaultIntakeC=20;
 internal const int CoolantMin=0,CoolantMax=100,IntakeMin=0,IntakeMax=50;
 internal static readonly B25Prestart Regular=new B25Prestart(DefaultCoolantC,DefaultIntakeC,false);
 internal readonly int CoolantC, IntakeC;
 internal readonly bool Requested;
 B25Prestart(int coolant,int intake,bool requested){
  Data.Need(coolant>=CoolantMin&&coolant<=CoolantMax&&intake>=IntakeMin&&intake<=IntakeMax,
   "Подготовка B25: ОЖ 0…100 °C, впуск 0…50 °C");
  CoolantC=coolant;IntakeC=intake;Requested=requested;
 }
 internal static B25Prestart Parse(string[] values){
  Data.Need(values.Length==3&&values[0]=="startprepared","Неполные условия пуска B25");
  int ect=0,iat=0;
  Data.Need(int.TryParse(values[1],NumberStyles.None,CultureInfo.InvariantCulture,out ect)
   &&int.TryParse(values[2],NumberStyles.None,CultureInfo.InvariantCulture,out iat),"Нужны целые градусы ОЖ и впуска");
  return new B25Prestart(ect,iat,true);
 }
 internal void Apply(ApproxM50 model){
  model.ResetStationary(CoolantC);
  if(Requested)model.Set(0,IntakeC);
 }
}
}
