using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;

namespace MotronicNative {
internal static class Release {
 public const string CatalogSha="15c46538f3a0f9ddac892ad341e17bf49ec5a4355d49c46788faaa8ea9e76e41";
 public const string ScalarSha="19b5805252ebe3491e7d6e89827d3aba4b2b7dc68b78307f3c177fb913a2749c";
 public static void LoadScalars(string dir,Dictionary<string,List<Scalar>> result){
  string path=Path.Combine(dir,"stock-scalars.json");
  if(!File.Exists(path))return;
  var b=Data.Bounded(path,250000);Data.Need(Data.Sha(b)==ScalarSha,"Не совпадает проверенный каталог полей KB44");
  var o=Data.Obj(Data.Json().DeserializeObject(Data.Utf8.GetString(b)));var entries=Data.Arr(o["entries"]);
  Data.Need(entries.Length==51,"Не совпадает количество полей KB44");
  var pins=new[]{new[]{Data.B25,"b25"},new[]{Data.B20,"b20"},new[]{Data.Cfaf,"cfaf"}};
  foreach(var pin in pins){
   var keys=new HashSet<string>();var list=new List<Scalar>();
   foreach(var ob in entries){
    var e=Data.Obj(ob);var variant=Data.Obj(Data.Obj(e["variants"])[pin[1]]);
    string addr=Data.Str(e,"cpu_address_hex");int offset=Data.Int(e["file_offset"]),width=Data.Int(e["width_bytes"]);
    bool named=pin[1]=="b25"&&Data.Bool(e,"role_verified_b25");
    string vis=named?Data.Str(e,"studio_visibility"):"audit_only";
    int raw=Data.Int(variant["raw_bits_unsigned"]);
    Data.Need((width==1||width==2)&&offset>=0&&offset+width<=32768&&offset+0x8000==Data.Hex(addr)&&Data.Str(variant,"rom_sha256")==pin[0]&&Data.Bool(variant,"raw_verified")&&keys.Add(addr+":"+width)&&!Data.Bool(e,"editable")&&raw>=0&&raw<(width==1?256:65536),"Нарушена привязка поля KB44 к профилю");
    string label=named?Data.Str(e,"label"):"Поле "+addr;
    string role=named?Data.Str(e,"role"):"Байты штатного ROM сверены; назначение и физическая шкала не подтверждены для этого профиля.";
    list.Add(new Scalar{Address=addr,Offset=offset,Width=width,Expected=raw,Name=label,Named=named,Role=role,Unit="RAW",Group=vis,Refs="KB44 · "+Data.Str(e,"id")});
   }
   result.Add(pin[0],list);
  }
 }
}
}