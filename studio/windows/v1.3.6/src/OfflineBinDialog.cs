using System;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Windows.Forms;

namespace MotronicNative {
internal sealed class OfflineBinDialog : Form {
 readonly Stock current,baseline;
 readonly RawBinComparison comparison;
 readonly ComboBox select=new ComboBox();
 readonly NumericUpDown page=new NumericUpDown();
 readonly TextBox metadata=new TextBox(),hex=new TextBox();
 readonly Label count=new Label();
 readonly Button prev=new Button(),next=new Button();
 readonly Font monospace=new Font(FontFamily.GenericMonospace,10);
 bool switching;
 Stock Image {get{return select.SelectedIndex==1?baseline:current;}}
 internal int PageNumber {get{return (int)page.Value;}}
 internal bool IsReadOnly {get{return hex.ReadOnly;}}
 internal string DisplayedHex {get{return hex.Text;}}
 internal string DisplayedMetadata {get{return metadata.Text;}}
 internal void GoToPage(int oneBased){page.Value=oneBased;}
 internal void ShowBaseline(){Data.Need(baseline!=null,"Нет второго BIN");select.SelectedIndex=1;}

 public OfflineBinDialog(Stock active,Stock other,RawBinComparison summary){
  current=active;baseline=other;comparison=summary;
  Text="Байты BIN · только чтение";ClientSize=new Size(850,570);MinimumSize=new Size(620,400);
  StartPosition=FormStartPosition.CenterParent;ShowInTaskbar=false;
  var layout=new TableLayoutPanel{Dock=DockStyle.Fill,RowCount=4,ColumnCount=1,Padding=new Padding(9)};
  layout.RowStyles.Add(new RowStyle(SizeType.Absolute,41));
  layout.RowStyles.Add(new RowStyle(SizeType.Absolute,109));
  layout.RowStyles.Add(new RowStyle(SizeType.Percent,100));
  layout.RowStyles.Add(new RowStyle(SizeType.Absolute,34));
  var controls=new FlowLayoutPanel{Dock=DockStyle.Fill,WrapContents=false};
  select.DropDownStyle=ComboBoxStyle.DropDownList;select.Width=190;
  select.Items.Add("Открытый BIN");if(baseline!=null)select.Items.Add("Базовый BIN");
  prev.Text="Назад";next.Text="Вперёд";page.Minimum=1;page.Width=76;
  count.AutoSize=true;count.Margin=new Padding(5,6,0,0);
  controls.Controls.AddRange(new Control[]{select,prev,page,next,count});
  metadata.ReadOnly=true;metadata.Multiline=true;metadata.Dock=DockStyle.Fill;
  metadata.ScrollBars=ScrollBars.Vertical;
  hex.ReadOnly=true;hex.Multiline=true;hex.Dock=DockStyle.Fill;hex.WordWrap=false;
  hex.ScrollBars=ScrollBars.Both;hex.Font=monospace;
  var close=new Button{Text="Закрыть",Dock=DockStyle.Right,DialogResult=DialogResult.Cancel};
  layout.Controls.Add(controls,0,0);layout.Controls.Add(metadata,0,1);
  layout.Controls.Add(hex,0,2);layout.Controls.Add(close,0,3);Controls.Add(layout);CancelButton=close;
  page.ValueChanged+=(s,e)=>{if(!switching)ShowPage();};
  prev.Click+=(s,e)=>{if(page.Value>page.Minimum)page.Value--;};
  next.Click+=(s,e)=>{if(page.Value<page.Maximum)page.Value++;};
  select.SelectedIndexChanged+=(s,e)=>{
   switching=true;try{page.Value=1;page.Maximum=RawBinView.PageCount(Image);}finally{switching=false;}
   ShowImage();
  };
  select.SelectedIndex=0;
 }
 void ShowImage(){
  var b=Image;
  metadata.Text=Path.GetFileName(b.Path)+" · "+b.Name+" · "+b.Bytes.Length.ToString(Data.Invariant)+" байт\r\n"
   +"SHA-256: "+b.Hash+"\r\n"
   +"HEX-адреса — смещения в файле. Банк не выделялся.\r\n"
   +(comparison==null?"Откройте базовый BIN, чтобы сравнить общие байты и хвосты.":comparison.Summary);
  ShowPage();
 }
 void ShowPage(){
  var rows=RawBinView.Page(Image,(int)page.Value-1);
  hex.Text=String.Join("\r\n",rows.Select(r=>r.FileOffset+"   "+r.Hex.PadRight(47)+"   "+r.Ascii));
  prev.Enabled=page.Value>page.Minimum;next.Enabled=page.Value<page.Maximum;
  count.Text="Страница "+page.Value.ToString(Data.Invariant)+" из "+page.Maximum.ToString(Data.Invariant)+" · 256 байт";
 }
 protected override void Dispose(bool disposing){base.Dispose(disposing);if(disposing)monospace.Dispose();}
}
}
