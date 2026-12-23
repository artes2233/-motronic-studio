// Explicit-open serial seam, shared by protocol adapters.
// SystemKlinePort constructor opens the selected port; never construct on startup.
// Serial ownership lives in StudioHost. No constructor enumerates or opens a port.
using System;
using System.IO;
using System.IO.Ports;
using System.Linq;
using System.Collections.Generic;
using System.Diagnostics;
using System.Text.RegularExpressions;
using Microsoft.Win32;

namespace MotronicNative {
internal interface IKlinePort : IDisposable {
 void Write(byte[] bytes);
 byte[] Read(int milliseconds);
}
internal sealed class SystemKlinePort : IKlinePort {
 readonly SerialPort port;
 internal SystemKlinePort(string name,int baud) {
  if(!Regex.IsMatch(name,@"^COM[1-9][0-9]{0,3}$"))throw new InvalidDataException("COM_NAME");
  port=new SerialPort(name,baud,Parity.None,8,StopBits.One);
  port.Handshake=Handshake.None;port.DtrEnable=false;port.RtsEnable=false;
  port.ReadTimeout=500;port.WriteTimeout=500;
  try{port.Open();port.DiscardInBuffer();}catch{port.Dispose();throw;}
 }
 public void Write(byte[] bytes){port.Write(bytes,0,bytes.Length);}
 public byte[] Read(int milliseconds) {
  port.ReadTimeout=Math.Max(1,milliseconds);
  try {
   int first=port.ReadByte(),n=Math.Min(4095,port.BytesToRead);
   var bytes=new byte[n+1];bytes[0]=(byte)first;
   int got=n==0?0:port.Read(bytes,1,n);return bytes.Take(got+1).ToArray();
  }catch(TimeoutException){return new byte[0];}
 }
 public void Dispose(){port.Dispose();}
}
}
