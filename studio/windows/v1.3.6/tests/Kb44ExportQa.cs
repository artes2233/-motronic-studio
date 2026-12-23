// Compile with ONLY the production Kb44Reference.cs and its embedded HTML; substitute file chooser and profile state.
using System;
using System.IO;
using System.Linq;
namespace MotronicNative {
internal class Stock {internal string Hash;internal bool Known;}
internal static class Data {internal const string B25="57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822";}
internal sealed partial class Studio {
 class Status {internal string Text;}
 Status status=new Status();Stock Stock;string path;int calls;
 string SavePath(string title,string filter,string name){calls++;return path;}
 static int checks=0;
 static void Need(bool b,string n){if(!b)throw new Exception(n);checks++;Console.WriteLine("PASS "+n);}
 public static void Main(string[] args){var dir=args[0];var c=new Studio();byte[] expected=File.ReadAllBytes(Path.Combine(dir,"kb44-951.html"));
 c.path=Path.Combine(dir,"test-output.html");c.ExportKb44Reference();Need(File.ReadAllBytes(c.path).SequenceEqual(expected),"detached B25 reference exact bytes");
 c.Stock=new Stock{Known=true,Hash=Data.B25};c.path=Path.Combine(dir,"stock-output.HTML");c.ExportKb44Reference();Need(File.ReadAllBytes(c.path).SequenceEqual(expected),"exact stock profile read-only export");
 c.path=Path.Combine(dir,"not-created.html");c.Stock=new Stock{Known=true,Hash="another profile"};var old=c.calls;c.ExportKb44Reference();Need(!File.Exists(c.path)&&c.calls==old,"known but mismatched image blocks before chooser");
 c.Stock.Known=false;c.Stock.Hash=Data.B25;c.ExportKb44Reference();Need(!File.Exists(c.path)&&c.calls==old,"unidentified profile blocks before chooser");
 c.Stock=null;c.path=null;c.ExportKb44Reference();Need(c.calls==old+1,"cancel respected");
 c.path=Path.Combine(dir,"not-written.bin");bool bad=false;try{c.ExportKb44Reference();}catch(InvalidDataException){bad=true;}Need(bad&&!File.Exists(c.path),"non-HTML file type refused");Console.WriteLine("TOTAL "+checks);
 }
}}
