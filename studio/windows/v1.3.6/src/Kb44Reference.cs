using System;
using System.IO;
namespace MotronicNative {
internal sealed partial class Studio {
 void ExportKb44Reference(){
  // A detached reference is allowed, but never present this 951 audit as another ROM's catalog.
  if(Stock!=null && (!Stock.Known || Stock.Hash!=Data.B25)){
   status.Text="Справочник KB44 относится только к стоку B25 / 951; выбран другой профиль.";
   return;
  }
  var p=SavePath("Экспорт справочника KB44 для B25 / 951","Справочник HTML (*.html)|*.html","KB44-B25-951.html");
  if(p==null)return;
  if(!String.Equals(Path.GetExtension(p),".html",StringComparison.OrdinalIgnoreCase))
    throw new InvalidDataException("Для справочника нужен отдельный файл .html");
  using(var s=typeof(Studio).Assembly.GetManifestResourceStream("MotronicNative.Kb44Reference.html")){
   if(s==null)throw new InvalidDataException("В этой сборке нет встроенного справочника KB44.");
   using(var bytes=new MemoryStream()){s.CopyTo(bytes);File.WriteAllBytes(p,bytes.ToArray());}
  }
  status.Text="Справочник KB44 сохранён. Откройте HTML в браузере. BIN и черновик не изменялись.";
 }
}
}
