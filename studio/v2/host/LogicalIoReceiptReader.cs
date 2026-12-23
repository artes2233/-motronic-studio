using System;
namespace MotronicNative {
internal sealed class LogicalIoWindowReceipt {
 internal readonly long Slot,Start,End,LastAckObserved,LastAckDue,LastBoardLatch,LastIgnitionLatch,LastHso0Tick;
 internal readonly int FuelAccepted,LastFuelWord,IgnitionWrites,LastIgnitionByte,Hso0Rise,Hso0Fall,LastHso0Timer,LastHso0Level;
 internal LogicalIoWindowReceipt(string[] w){
  IacReceiptReader.Require(w!=null&&w.Length==21&&w[0]=="J2","Неполная запись логических выходов VM");
  var n=new long[21];for(int i=1;i<n.Length;i++)n[i]=IacReceiptReader.Number(w[i],IacReceiptReader.SafeInteger);
  Slot=n[1];Start=n[2];End=n[3];IacReceiptReader.Require(End>Start,"Неверное окно выходов VM");
  FuelAccepted=Count(n[4]);LastAckObserved=n[5];LastAckDue=n[6];LastBoardLatch=n[7];
  for(int i=8;i<=12;i++)IacReceiptReader.Require(n[i]<=255,"Неверный байт пакета VM");
  LastFuelWord=(int)(n[11]+256*n[12]);
  if(FuelAccepted==0){for(int i=5;i<=12;i++)IacReceiptReader.Require(n[i]==0,"Нет подтверждения пакета VM");}
  else IacReceiptReader.Require(InWindow(LastAckObserved)&&LastAckDue<=LastAckObserved&&LastBoardLatch+32==LastAckDue,"Неверное время подтверждения пакета VM");
  IgnitionWrites=Count(n[13]);LastIgnitionLatch=n[14];LastIgnitionByte=(int)n[15];
  IacReceiptReader.Require(n[15]<=255&&(IgnitionWrites==0?n[14]==0&&n[15]==0:InWindow(n[14])),"Неверная квитанция записи 6041 VM");
  Hso0Rise=Count(n[16]);Hso0Fall=Count(n[17]);LastHso0Tick=n[18];LastHso0Timer=(int)n[19];LastHso0Level=(int)n[20];
  IacReceiptReader.Require(Hso0Rise+Hso0Fall==0?n[18]==0&&n[19]==0&&n[20]==0:InWindow(n[18])&&(n[19]==1||n[19]==2)&&n[20]<=1&&(n[20]==1?Hso0Rise:Hso0Fall)>0,"Неверная квитанция перехода HSO0 VM");
 }
 bool InWindow(long tick){return tick>=Start&&tick<=End;}
 static int Count(long n){IacReceiptReader.Require(n<=65535,"Слишком много событий VM в окне");return (int)n;}
 internal object AsEvidence(string run,long nativeHz){
  IacReceiptReader.Require(!String.IsNullOrEmpty(run)&&nativeHz==12000000,"Неверный профиль выходов VM");
  return new{schema="studio-v2-b25-logical-io/v1",source="STOCK_B25_VM_IO",run=run,slot=Slot,nativeStart=Start,nativeEnd=End,nativeHz=nativeHz,hso0=new{rise=Hso0Rise,fall=Hso0Fall},fuel6040=new{accepted=FuelAccepted,lastRaw=FuelAccepted==0?(int?)null:LastFuelWord,lastNativeTick=FuelAccepted==0?(long?)null:LastAckObserved},ignition6041=new{writes=IgnitionWrites}};
 }
}
internal sealed class LogicalIoReceiptReader {
 readonly bool enabled;LogicalIoWindowReceipt pending,previous;
 internal LogicalIoReceiptReader(bool pinnedTraceEnabled){enabled=pinnedTraceEnabled;}
 internal bool NoPending {get{return pending==null;}}
 internal void Read(string[] w){IacReceiptReader.Require(enabled,"Наблюдатель логических выходов VM не разрешён");IacReceiptReader.Require(pending==null,"Повтор записи логических выходов VM");pending=new LogicalIoWindowReceipt(w);}
 internal LogicalIoWindowReceipt Confirm(long slot,long start,long end){
  if(!enabled)return null;
  IacReceiptReader.Require(pending!=null&&pending.Slot==slot&&pending.Start==start&&pending.End==end,"Логические выходы VM не совпадают с кадром");
  IacReceiptReader.Require(previous==null?slot==0&&start==0:slot==previous.Slot+1&&start==previous.End,"Нарушена непрерывность логических выходов VM");
  previous=pending;pending=null;return previous;
 }
}
}
