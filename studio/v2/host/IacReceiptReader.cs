using System;
using System.Globalization;
using System.IO;
namespace MotronicNative {
internal sealed class IacChannelReceipt {
 internal readonly int Initial,Final,CamRise,CamFall,DirectRise,DirectFall;
 internal readonly long HighTicks;
 internal IacChannelReceipt(string[] w,int off,long span){
  Initial=(int)IacReceiptReader.Number(w[off],1);Final=(int)IacReceiptReader.Number(w[off+1],1);HighTicks=IacReceiptReader.Number(w[off+2],span);
  CamRise=(int)IacReceiptReader.Number(w[off+3],65535);CamFall=(int)IacReceiptReader.Number(w[off+4],65535);
  DirectRise=(int)IacReceiptReader.Number(w[off+5],65535);DirectFall=(int)IacReceiptReader.Number(w[off+6],65535);
  var rises=CamRise+DirectRise;var falls=CamFall+DirectFall;
  IacReceiptReader.Require(rises-falls==Final-Initial,"Противоречивые переходы РХХ VM");
  IacReceiptReader.Require(rises+falls!=0||HighTicks==(Initial==1?span:0),"Противоречивый постоянный уровень РХХ VM");
 }
 internal object View(){return new{initial=Initial,final=Final,highTicks=HighTicks,camRise=CamRise,camFall=CamFall,directRise=DirectRise,directFall=DirectFall};}
}
internal sealed class IacWindowReceipt {
 internal readonly long Slot,Start,End;
 internal readonly IacChannelReceipt Hso2,Hso3;
 internal IacWindowReceipt(string[] w){
  IacReceiptReader.Require(w!=null&&w.Length==18&&w[0]=="J1","Неполная запись РХХ VM");
  Slot=IacReceiptReader.Number(w[1],IacReceiptReader.SafeInteger);Start=IacReceiptReader.Number(w[2],IacReceiptReader.SafeInteger);End=IacReceiptReader.Number(w[3],IacReceiptReader.SafeInteger);
  IacReceiptReader.Require(End>Start,"Неверное окно РХХ VM");
  Hso2=new IacChannelReceipt(w,4,End-Start);Hso3=new IacChannelReceipt(w,11,End-Start);
 }
 internal object AsEvidence(string run,long nativeHz){
  IacReceiptReader.Require(!String.IsNullOrEmpty(run)&&nativeHz==12000000,"Неверный профиль РХХ VM");
  return new{schema="studio-v2-b25-iac/v1",source="STOCK_B25_VM_IOS0",run=run,slot=Slot,nativeStart=Start,nativeEnd=End,nativeHz=nativeHz,hso2=Hso2.View(),hso3=Hso3.View()};
 }
}
internal sealed class IacReceiptReader {
 internal const long SafeInteger=9007199254740991L;
 readonly bool enabled;IacWindowReceipt pending,previous;
 internal IacReceiptReader(bool pinnedTraceEnabled){enabled=pinnedTraceEnabled;}
 internal bool NoPending {get{return pending==null;}}
 internal void Read(string[] w){Require(enabled,"Наблюдатель РХХ VM не разрешён");Require(pending==null,"Повтор записи РХХ VM");pending=new IacWindowReceipt(w);}
 internal IacWindowReceipt Confirm(long slot,long start,long end){
  if(!enabled)return null;
  Require(pending!=null&&pending.Slot==slot&&pending.Start==start&&pending.End==end,"РХХ VM не совпадает с кадром");
  if(previous==null)Require(slot==0&&start==0,"Нет начала потока РХХ VM");
  else Require(slot==previous.Slot+1&&start==previous.End&&pending.Hso2.Initial==previous.Hso2.Final&&pending.Hso3.Initial==previous.Hso3.Final,"Нарушена непрерывность РХХ VM");
  previous=pending;pending=null;return previous;
 }
 internal static void Require(bool ok,string reason){if(!ok)throw new InvalidDataException(reason);}
 internal static long Number(string s,long max){
  Require(!String.IsNullOrEmpty(s)&&s.Length<=16,"Неверное поле квитанции VM");
  foreach(char ch in s)Require(ch>='0'&&ch<='9',"Неверное поле квитанции VM");
  long v;Require(long.TryParse(s,NumberStyles.None,CultureInfo.InvariantCulture,out v)&&v>=0&&v<=max,"Число вне границ РХХ VM");return v;}
}
}
