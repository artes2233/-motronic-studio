using System;
using System.IO;
namespace MotronicNative {
internal static class ActuatorReceiptTest {
 static int checks;
 static void Good(bool v){if(!v)throw new InvalidOperationException("receipt assertion "+checks);checks++;}
 static void Reject(Action f){try{f();}catch(InvalidDataException){checks++;return;}throw new InvalidOperationException("accepted bad receipt "+checks);}
 const string A="J1 0 0 480006 0 1 220000 2 1 0 0 1 0 250000 1 1 0 1";
 const string B="J1 1 480006 960004 1 1 479998 0 0 0 0 0 0 0 0 0 0 0";
 const string C="J2 0 0 480006 1 160 132 100 1 2 3 52 18 1 200 9 1 1 230 1 0";
 const string D="J2 1 480006 960004 1 480030 480022 479990 0 0 0 0 0 0 0 0 0 0 0 0 0";
 const string Empty="J2 0 0 480006 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0";
 static string[] T(string s){return s.Split(' ');}
 static string[] Bad(string s,int i,string v){var w=T(s);w[i]=v;return w;}
 static void Main(){
  var a=new IacReceiptReader(true);Good(a.NoPending);a.Read(T(A));Good(!a.NoPending);
  var f=a.Confirm(0,0,480006);Good(a.NoPending&&f.Hso2.HighTicks==220000&&f.Hso3.DirectFall==1);
  a.Read(T(B));Good(a.Confirm(1,480006,960004).Hso2.HighTicks==479998);
  a=new IacReceiptReader(false);Good(a.Confirm(0,0,480006)==null);Reject(()=>a.Read(T(A)));
  a=new IacReceiptReader(true);Reject(()=>a.Confirm(0,0,480006));a.Read(T(A));Reject(()=>a.Read(T(A)));Reject(()=>a.Confirm(0,0,480005));Reject(()=>a.Confirm(1,0,480006));a.Confirm(0,0,480006);
  a.Read(T("J1 1 480006 960004 0 0 0 0 0 0 0 0 0 0 0 0 0 0"));Reject(()=>a.Confirm(1,480006,960004));
  Reject(()=>new IacWindowReceipt(Bad(A,6,"480007")));Reject(()=>new IacWindowReceipt(Bad(A,7,"3")));Reject(()=>new IacWindowReceipt(Bad(B,6,"1")));Reject(()=>new IacWindowReceipt(Bad(A,4,"2")));Reject(()=>new IacWindowReceipt(Bad(A,3,"0")));Reject(()=>new IacWindowReceipt(Bad(A,1,"9007199254740992")));Reject(()=>f.AsEvidence("test",8000000));
  Reject(()=>new IacWindowReceipt(Bad(A,6,"1\0")));
  var o=new LogicalIoReceiptReader(true);o.Read(T(C));Good(!o.NoPending);var g=o.Confirm(0,0,480006);Good(o.NoPending&&g.LastFuelWord==4660&&g.FuelAccepted==1);
  o.Read(T(D));Good(o.Confirm(1,480006,960004).LastBoardLatch==479990);
  o=new LogicalIoReceiptReader(false);Good(o.Confirm(0,0,480006)==null);Reject(()=>o.Read(T(C)));
  o=new LogicalIoReceiptReader(true);Reject(()=>o.Confirm(0,0,480006));o.Read(T(C));Reject(()=>o.Read(T(C)));Reject(()=>o.Confirm(0,0,480005));Reject(()=>o.Confirm(1,0,480006));o.Confirm(0,0,480006);
  Good(new LogicalIoWindowReceipt(T(Empty)).FuelAccepted==0);
  Reject(()=>new LogicalIoWindowReceipt(Bad(C,5,"131")));Reject(()=>new LogicalIoWindowReceipt(Bad(C,6,"133")));Reject(()=>new LogicalIoWindowReceipt(Bad(C,5,"480007")));Reject(()=>new LogicalIoWindowReceipt(Bad(C,11,"256")));Reject(()=>new LogicalIoWindowReceipt(Bad(C,14,"480007")));Reject(()=>new LogicalIoWindowReceipt(Bad(C,19,"3")));Reject(()=>new LogicalIoWindowReceipt(Bad(C,17,"0")));Reject(()=>new LogicalIoWindowReceipt(Bad(Empty,8,"1")));Reject(()=>new LogicalIoWindowReceipt(Bad(Empty,18,"1")));Reject(()=>g.AsEvidence("test",8000000));
  Console.WriteLine("PASS "+checks+" receipt parser assertions (synthetic only, no native ECU session)");
 }
}
}
