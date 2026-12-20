using System;
using System.IO;
using System.Text;

namespace MotronicNative {
internal interface IStandWorkerFault {
 string ObservationFailure {get;}
}
internal sealed class NativeObserverFramer {
 internal const int LegacyLineLimit=256, HsiWindowLimit=2048, F0fcWindowLimit=512;
 readonly StringBuilder line=new StringBuilder();
 readonly Action<string> output;
 readonly bool allowTwoModelRecords;
 int limit=LegacyLineLimit;
 internal NativeObserverFramer(Action<string> take,bool allow){output=take;allowTwoModelRecords=allow;}
 internal void Push(byte[] b,int count){
  Data.Need(b!=null&&count>=0&&count<=b.Length,"Некорректный буфер наблюдателя");
  for(int i=0;i<count;i++){
   byte q=b[i];
   if(q==10){output(line.ToString().TrimEnd('\r'));line.Clear();limit=LegacyLineLimit;continue;}
   Data.Need(q==13||(q>=32&&q<=126),"Недопустимый байт журнала наблюдателя");
   if(line.Length==LegacyLineLimit&&limit==LegacyLineLimit&&allowTwoModelRecords){
    // The native worker is SHA pinned. Only the two known long record prefixes
    // receive their fixed length bound; CPU, memory and total stderr caps are unchanged.
    string prefix=line.ToString(0,Math.Min(line.Length,24));
    if(prefix.StartsWith("MODEL_HSI1_EDGE_WINDOW,",StringComparison.Ordinal))limit=HsiWindowLimit;
    else if(prefix.StartsWith("F0FC_READ,",StringComparison.Ordinal))limit=F0fcWindowLimit;
   }
   Data.Need(line.Length<limit,"Сверхлимитная строка журнала наблюдателя VM ("+limit+")");
   line.Append((char)q);
  }
 }
}
}

