using System;
using System.Linq;

namespace MotronicNative {
internal static class LiveF0FCReader {
 // Only the pinned stock virtual transport calls this reader. It does not use DME31
 // values as coordinates; it accepts a completed lookup from the internal worker.
 internal static ObservedMapFrame Parse(string line,string runId,int epoch,long modelTick,long hostNs){
  var a=line.Split(',');
  Data.Need(a.Length>=10&&a.Length<=14&&a[0]=="F0FC_READ","Повреждена квитанция F0FC");
  int ep=MapBodyIndex.Number(a[1]);
  long serial=MapBodyIndex.LNumber(a[2]),first=MapBodyIndex.LNumber(a[3]),last=MapBodyIndex.LNumber(a[4]);
  if(ep!=epoch||ep<1||last<=first||last>modelTick||serial<1)return null;
  var route=MapTrackRoute.LiveF0FC;
  var part=a.Skip(8).Select((blob,index)=>{
   var u=blob.Split(':').Select(MapBodyIndex.LNumber).ToArray();
   Data.Need(u.Length==9&&u[0]>=first&&u[0]<last&&u[3]<=255&&u[4]<16&&u[5]<12&&u[2]==0xf11c+12*u[4]+u[5]&&u[7]>0&&u[6]<=u[7]&&u[8]<=1&&
    route.OperandPCs.Contains((int)u[1]),"Повреждена привязка прочитанной ячейки F0FC");
   return new ObservedMapCell(u[0],index+1,(int)u[1],(int)u[2],(int)u[3],u[6]/(double)u[7],u[8]==1,MapAccessEvidence.NativeBodyOperandRead);
  }).ToArray();
  Data.Need(part.Length>=2&&part.Zip(part.Skip(1),(x,y)=>x.Tick<y.Tick).All(z=>z),"Неполный или повторённый lookup");
  long seen=hostNs-Math.Max(0L,(long)((modelTick-last)*1e9/ContinuousStand.Hz));
  return new ObservedMapFrame(MapTraceKey.ForRoute(route,runId,ep),serial,first,last,seen,route.Caller,route.Descriptor,
   MapBodyIndex.Number(a[5]),MapBodyIndex.Number(a[6]),MapBodyIndex.Number(a[7]),MapAccessEvidence.NativeBodyOperandRead,part);
 }
}
}
