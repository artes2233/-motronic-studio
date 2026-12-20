using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Drawing;
using System.Windows.Forms;
using System.Collections.Generic;
using MotronicAB;

namespace MotronicNative {
 // Same assembly as Studio and DiagnosticABView.cs. UI-thread lifetime.
 internal sealed class AbReviewStudioBridge : IDisposable {
  readonly StreamReview journal;
  readonly StandSnapshot archive;
  readonly R3Inputs profile;
  readonly int index;
  readonly bool wasPaused;
  bool closed;
  internal readonly ReviewKey Bookmark;
  internal readonly Run A;
  internal Run B {get;private set;}
  internal ReviewKey BBookmark {get;private set;}
  internal Comparison Result {get;private set;}
  internal AbReviewStudioBridge(StreamReview selected,R3Inputs input){
   Data.Need(selected!=null && selected.Archive && !selected.Legacy && selected.Key!=null,
     "Сначала выберите подтверждённый архив журнала.");
   journal=selected;profile=input;archive=selected.Buffer;index=selected.Index;
   Bookmark=selected.Key;wasPaused=selected.Paused;
   A=Adapt(archive,"A");
  }
  static Run Adapt(StandSnapshot s,string role){
   Data.Need(s.Stopped&&!s.Failed&&s.Count>0&&s.Count==s.Points.Length,"Неполный снимок.");
   var r=new Run{Id=s.Id,Role=role,Source=StreamReview.Origin,Rom=Data.B25,Mask=Data.Mask,
    Clock=Session.Clock,Prg=Data.Prg,Count=s.Count};
   foreach(var item in s.Points){
    var p=item.Native;
    var sample=new Sample{Id=s.Id,Job=p.Channel.Job,Unit=p.Channel.Unit,Encoding=p.Channel.Encoding,
     Epoch=checked((int)p.Epoch),Slot=checked((int)p.Slot),Sequence=checked((int)p.Sequence),
     Request=p.Request,Response=p.Response,Raw=checked((int)p.Raw),Display=p.Display};
    r.Points.Add(sample.Slot,sample);
   }
   return r;
  }
  void Active(){
   Data.Need(!closed&&journal.Archive&&ReferenceEquals(archive,journal.Buffer),"Архив уже сменился.");
  }
  internal AbCompletionReceipt Receipt {get;private set;}
  internal string Completion {get{return Receipt==null?"Завершение не подтверждено":"Штатное завершение подтверждено";}}
  internal static StandSnapshot ReadBytes(byte[] bytes,R3Inputs input,out int pos,out bool legacy){
   var tmp=Path.Combine(Path.GetTempPath(),Guid.NewGuid().ToString("N")+".csv");
   using(var f=new FileStream(tmp,FileMode.CreateNew,FileAccess.Write,FileShare.Read,4096,FileOptions.DeleteOnClose)){
    f.Write(bytes,0,bytes.Length);f.Flush();
    return ReviewCsv.Read(tmp,input,out pos,out legacy);
   }
  }
  internal void SelectB(string path,string expectedFileSha=null,string receiptPath=null){
   Active();
   if(receiptPath==null){
    string sibling=Path.ChangeExtension(path,".receipt.json");
    try{File.GetAttributes(sibling);receiptPath=sibling;}
    catch(FileNotFoundException){}
   }
   var proof=receiptPath==null?null:AbCompletionReceipt.Load(receiptPath,profile);
   var bytes=Data.Bounded(path,1048576);
   if(expectedFileSha!=null)Data.Need(String.Equals(Data.Sha(bytes),expectedFileSha,StringComparison.OrdinalIgnoreCase),"SHA-256 файла B не совпадает.");
   int pos;bool legacy;
   var snapshot=ReadBytes(bytes,profile,out pos,out legacy);
   if(proof!=null)proof.Bind(bytes,snapshot,legacy,profile);
   Data.Need(!legacy||proof!=null,"Завершение не подтверждено · для CSV без встроенного SHA нужна квитанция.");
   Data.Need(pos>=0&&snapshot.Id!=A.Id,"Нужен другой прогон.");
   var candidate=Adapt(snapshot,"B");
   var p=candidate.Points[pos];
   var key=new ReviewKey(candidate.Source,candidate.Rom,candidate.Mask,candidate.Id,p.Epoch,p.Response);
   var comparison=new Comparison(A,candidate,new List<Mark>());
   Active();
   Receipt=proof;B=candidate;BBookmark=key;Result=comparison;
  }
  static Mark Range(Run run,int first,int last){
   Data.Need(first>=0&&last>=first&&last<run.Count&&run.Points[first].Epoch==run.Points[last].Epoch,
      "Выберите границы в одной эпохе каждого прогона.");
   var p=run.Points[first];
   return new Mark{Name="S1",Role=run.Role,RunId=run.Id,Epoch=p.Epoch,First=first,End=last+1,
      Anchor=p.Response,Kind="EXPLICIT_RESPONSE_RANGE"};
  }
  internal void Stage(int fromA,int toA,int fromB,int toB){
   Active();Data.Need(B!=null,"Не выбран B.");
   Result=new Comparison(A,B,new List<Mark>{Range(A,fromA,toA),Range(B,fromB,toB)});
  }
  internal void ClearStage(){Active();if(B!=null)Result=new Comparison(A,B,new List<Mark>());}
  // ReviewCsv has no pedal, model intake or applied_tick. Do not export default zeroes.
  static string Fields(Sample s){
   if(s==null)return new string(';',8);
   return String.Join(";",s.Epoch,s.Slot,s.Sequence,s.Request,s.Response,s.Raw,s.Encoding,s.Display,s.Unit);
  }
  internal string Export(){
   Active();Data.Need(Result!=null,"Не выбран B.");
   var t=new StringBuilder("source;rom;mask;stage;offset;job;run_id_A;run_id_B;anchor_A;anchor_B");
   foreach(var side in new[]{"A","B"})foreach(var field in "epoch slot sequence request_tick response_tick raw encoding display unit".Split(' '))t.Append(";"+side+"_"+field);
   t.AppendLine(";delta_raw;delta;status;B_completion;B_source_sha256;B_receipt_sha256;B_power_off_tick");
   foreach(var p in Result.Rows)t.AppendLine(String.Join(";",A.Source,A.Rom,A.Mask,p.Stage,p.Offset<0?"":p.Offset.ToString(),p.Job,A.Id,B.Id,
    p.MA==null?"":p.MA.Anchor.ToString(),p.MB==null?"":p.MB.Anchor.ToString(),Fields(p.A),Fields(p.B),p.RawDiff,p.Delta,p.Reason,Completion,Receipt==null?"":Receipt.CsvSha,Receipt==null?"":Receipt.ReceiptSha,Receipt==null?"":Receipt.OffTick.ToString()));
   return t.ToString();
  }
  public void Dispose(){
   if(closed)return;closed=true;
   // Never reload a file or overwrite a newer journal.
   if(!journal.Archive||!ReferenceEquals(journal.Buffer,archive))return;
   if(!wasPaused)journal.Current();
   else{
    while(journal.Index!=index){
     int old=journal.Index;journal.Step(Math.Sign(index-old));
     if(old==journal.Index)break;
    }
    journal.Pause();
   }
   Data.Need(Bookmark.Matches(journal.Key),"Закладка архива изменилась.");
  }
  internal static void Open(IWin32Window owner,StreamReview selected,R3Inputs input){
   using(var bridge=new AbReviewStudioBridge(selected,input))
   using(var picker=new OpenFileDialog{Title="Слот B · CSV или квитанция",Filter="Архив B|*.csv;*.receipt.json",RestoreDirectory=true}){
    if(picker.ShowDialog(owner)!=DialogResult.OK)return;
    var file=picker.FileName;
    if(file.EndsWith(".receipt.json",StringComparison.OrdinalIgnoreCase))
     bridge.SelectB(Path.Combine(Path.GetDirectoryName(file),"live.csv"),null,file);
    else bridge.SelectB(file);
    bridge.Show(owner);
   }
  }
  void Show(IWin32Window owner){
   using(var f=new Form{Text="A/B   •   Архивы Studio 1.3.4",Width=1150,Height=740,MinimumSize=new Size(960,600),StartPosition=FormStartPosition.CenterParent}){
    var title=new Label{Dock=DockStyle.Top,Height=56,Padding=new Padding(8),Text="A   "+A.Id+"    •    "+Bookmark.Tick+"\nB   "+B.Id+"    •    "+BBookmark.Tick+"    •    "+Completion,ForeColor=Receipt==null?Color.DarkOrange:Color.DarkGreen};
    var bar=new FlowLayoutPanel{Dock=DockStyle.Top,Height=76,Padding=new Padding(5)};
    var job=new ComboBox{DropDownStyle=ComboBoxStyle.DropDownList,Width=220};
    job.Items.AddRange(A.Points.Values.Concat(B.Points.Values).Select(p=>p.Job).Distinct().ToArray());job.SelectedIndex=0;
    bar.Controls.Add(job);
    Func<string,Run,int,NumericUpDown> slot=(label,r,v)=>{
     bar.Controls.Add(new Label{Text=label,AutoSize=true,Padding=new Padding(0,5,0,0)});
     var n=new NumericUpDown{Width=55,Maximum=r.Count-1,Value=v};bar.Controls.Add(n);return n;
    };
    var a0=slot("A от",A,index);var a1=slot("до",A,A.Count-1);
    var b0=slot("B от",B,B.Points.Values.Single(p=>p.Response==BBookmark.Tick).Slot);var b1=slot("до",B,B.Count-1);
    var align=new CheckBox{Text="Общая стадия (слоты включительно)",AutoSize=true};
    var save=new Button{Text="Экспорт CSV",AutoSize=true};
    var exit=new Button{Text="К журналу",AutoSize=true,DialogResult=DialogResult.Cancel};
    bar.Controls.AddRange(new Control[]{align,save,exit});f.CancelButton=exit;
    var plot=new Panel{Dock=DockStyle.Top,Height=204};
    var grid=new DataGridView{Dock=DockStyle.Fill,AllowUserToAddRows=false,ReadOnly=true,RowHeadersVisible=false,AutoSizeColumnsMode=DataGridViewAutoSizeColumnsMode.Fill};
    foreach(string name in new[]{"Стадия","Слот A","Такт A","RAW A","A","Слот B","Такт B","RAW B","B","Δ","Статус"})grid.Columns.Add(name,name);
    f.Controls.AddRange(new Control[]{grid,plot,bar,title});
    var rows=new List<Pair>();
    plot.Paint+=(s,e)=>Plot.Draw(e.Graphics,plot.ClientRectangle,f.Font,rows);
    plot.Resize+=delegate{plot.Invalidate();};
    Action refresh=()=>{
     rows=Result.Rows.Where(p=>p.Job==(string)job.SelectedItem).ToList();grid.Rows.Clear();
     foreach(var p in rows){
      var x=p.A;var y=p.B;
      grid.Rows.Add(p.Stage,x==null?"":x.Slot.ToString(),x==null?"":x.Response.ToString(),x==null?"":x.Raw.ToString(),x==null?"":x.Display+" "+x.Unit,
        y==null?"":y.Slot.ToString(),y==null?"":y.Response.ToString(),y==null?"":y.Raw.ToString(),y==null?"":y.Display+" "+y.Unit,p.Delta,p.Reason);
     }
     plot.Invalidate();
    };
    foreach(var num in new[]{a0,a1,b0,b1})num.ValueChanged+=delegate{align.Checked=false;};
    align.CheckedChanged+=delegate{
     try{if(align.Checked)Stage((int)a0.Value,(int)a1.Value,(int)b0.Value,(int)b1.Value);else ClearStage();refresh();}
     catch(InvalidDataException ex){if(align.Checked)align.Checked=false;MessageBox.Show(f,ex.Message);}
    };
    job.SelectedIndexChanged+=delegate{refresh();};
    save.Click+=delegate{
     using(var d=new SaveFileDialog{FileName="Review_AB.csv",Filter="CSV|*.csv",RestoreDirectory=true}){
      if(d.ShowDialog(f)!=DialogResult.OK)return;
      try{using(var stream=new FileStream(d.FileName,FileMode.CreateNew,FileAccess.Write))
       using(var w=new StreamWriter(stream,new UTF8Encoding(true)))w.Write(Export());}
      catch(Exception ex){MessageBox.Show(f,ex.Message);}
     }
    };
    refresh();f.ShowDialog(owner);
   }
  }
 }
}
