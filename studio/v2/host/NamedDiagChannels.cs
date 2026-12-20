using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;

namespace MotronicNative {
internal sealed class Channel {
 public readonly string Job,Name,Unit,UiUnit,Encoding;
 public Channel(string job,string name,string unit,string ui,string encoding){Job=job;Name=name;Unit=unit;UiUnit=ui;Encoding=encoding;}
}
internal sealed class Point {
 public long Epoch,Slot,Sequence,Request,Response,Raw;
 public Channel Channel;
 public string Display;
 public double Value;
}
internal static class NamedDiagChannels {
 public static readonly Channel[] Channels={
  new Channel("STATUS_MOTORDREHZAHL","Обороты","1/min","об/мин","RAW8"),
  new Channel("STATUS_MOTORTEMPERATUR","ОЖ (диагн.)","Grad C","°C","RAW10"),
  new Channel("STATUS_AN_LUFTTEMPERATUR","Впуск (диагн.)","Grad C","°C","RAW10"),
  new Channel("STATUS_LMM_VOLT","ДМРВ","V","В","RAW10"),
  new Channel("STATUS_DKP_VOLT","Дроссель","V","В","RAW10"),
  new Channel("STATUS_UBATT","Питание","V","В","RAW10"),
  new Channel("STATUS_ZUENDWINKEL","Угол (диагн.)","Grad KW","° коленвала","RAW8"),
  new Channel("STATUS_L_SONDE","Лямбда-зонд","V","В","RAW10")
 };
}
}
