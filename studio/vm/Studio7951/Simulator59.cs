using System;
using System.Linq;
using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Diagnostics;
using System.Text;
partial class Studio {
 string Simulate(string root,int adc,int interval,string custom,byte[] external=null,int mode=0){
  string dir=Path.Combine(root,"VM59_"+DateTime.Now.ToString("yyyyMMdd_HHmmss_fff")+"_"+Guid.NewGuid().ToString("N").Substring(0,8));
  Directory.CreateDirectory(dir);
  var image=external??Seal(work);Write(Path.Combine(dir,"project.bin"),image);
  Write(Path.Combine(dir,"mask.dat"),Resource("mask.dat"));
  string csv=Path.Combine(dir,"inputs.csv");
  if(custom!=null)File.Copy(custom,csv);
  else using(var f=new StreamWriter(csv,false,Encoding.ASCII)){
   if(mode>=4)interval=mode==6?1500:3000; int delay=mode==6?48000:0;
   if(mode!=3){
   f.WriteLine(mode==2?"0;BUS;0x6041;0":mode==1?"0;BOARD;0;0":"0;BOARD;0;32");f.WriteLine("0;ADC;0;"+adc);
   for(int i=0;i<60000000/interval+60;i++)if(i%60<58){
    if((mode==7&&i>=2010&&i<2054)||(mode==8&&i>=2010&&i<2055)||(mode==4&&i==2010)||(mode==5&&i>=2010&&i<2610))continue;
    f.WriteLine(((2*i+1)*interval+delay)+";HSI;1;1");
    f.WriteLine(((2*i+2)*interval+delay)+";HSI;1;0");
   }
  }
  }
  string exe=Path.Combine(dir,"VM405.exe");
  Write(exe,Resource("VM405.exe"));
  var info=new ProcessStartInfo(exe,"project.bin mask.dat inputs.csv run 4000000 0 0 16"){
   WorkingDirectory=dir,UseShellExecute=false,CreateNoWindow=true,RedirectStandardError=true};
  using(var p=Process.Start(info)){
   if(!p.WaitForExit(30000)){p.Kill();throw new IOException("Эмулятор не завершился за 30 с. "+dir);}
   if(p.ExitCode!=0)throw new IOException("Ошибка VM59. "+p.StandardError.ReadToEnd()+" "+dir);
  }
  return Path.Combine(dir,"run");
 }
 void Simulator(){
  var panel=new StackPanel{Margin=new Thickness(18)};
  var w=new Window{Owner=win,Content=new ScrollViewer{Content=panel,VerticalScrollBarVisibility=ScrollBarVisibility.Auto},MaxHeight=SystemParameters.WorkArea.Height*0.9,Title="VM59   /   "+Identify(work),Width=580,SizeToContent=SizeToContent.Height,WindowStartupLocation=WindowStartupLocation.CenterOwner,Background=ColorOf("#16212F"),Foreground=ColorOf("#E6F0FB")};
  Action<string> label=s=>panel.Children.Add(new TextBlock{Text=s,TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,6,0,6)});
  label("Проверка текущего проекта   •   4 млн шагов без COM\nМодель обмена 6040 экспериментальная. Внешние входы по умолчанию нулевые. CSV задаёт свой режим.");
  var mode=new ComboBox{ItemsSource=new[]{"60−2 • подтверждение P0.6 через 32 такта","60−2 • без подтверждения","60−2 • прежний режим 6041 = 0","Без внешних сигналов и АЦП","Пропуск одного зуба • 3000 тактов","Пауза 10 оборотов • 3000 тактов","HSI после 48000 тактов • 1500 тактов","Пропуск 44 позиций • 3000 тактов","Пропуск 45 позиций • 3000 тактов"},SelectedIndex=0,Padding=new Thickness(6)};
  panel.Children.Add(mode);
  label("АЦП ДМРВ 0…255");var adc=new TextBox{Text="100",Padding=new Thickness(6)};panel.Children.Add(adc);
  label("Полупериод HSI1 в тактах генератора");var speed=new ComboBox{ItemsSource=new[]{1500,3000,6000,12000,24000},SelectedIndex=1,Height=32};panel.Children.Add(speed);
  mode.SelectionChanged+=(sender,args)=>{speed.IsEnabled=mode.SelectedIndex<3;adc.IsEnabled=mode.SelectedIndex!=3;};
  var custom=new Button{Content="Свой сценарий CSV вместо настроек выше",Margin=new Thickness(0,10,0,6),Height=32};panel.Children.Add(custom);
  var go=new Button{Content="Запустить выбранную модель",Height=36};panel.Children.Add(go);
  var fileRun=new Button{Content="Проверить исходный BIN без пересчёта КС",Height=34,Margin=new Thickness(0,6,0,0)};panel.Children.Add(fileRun);
  var msg=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,10,0,6),Foreground=ColorOf("#65DEBF")};panel.Children.Add(msg);
  var open=new Button{Content="Папка результатов",Height=32,IsEnabled=false};panel.Children.Add(open);
  string result=null;
  byte[] ext=null;
  Action<string> run=file=>{
   int code=0;if(file==null&&mode.SelectedIndex!=3)Require(int.TryParse(adc.Text,out code)&&code>=0&&code<=255,"АЦП от 0 до 255");
   result=Simulate(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments),"ENG7951","VM"),code*4,(int)speed.SelectedItem,file,ext,mode.SelectedIndex);
   var b=File.ReadAllBytes(Path.Combine(result,"memory.bin"));
   var lines=File.ReadAllLines(Path.Combine(result,"summary.txt"));
   msg.Text="Финальный снимок   •   457C = "+Word(b,0x457c)+"   R8C = "+Word(b,140)+"   44D0 = "+Word(b,0x44d0)+"\nПодстановка 4006.2   "+((b[0x4006]&4)!=0?"да":"нет")+"\n"+String.Join("   ",lines.Where(x=>x.StartsWith("e271:")||x.StartsWith("c35b:")||x.StartsWith("software_resets=")||x.StartsWith("ROM_check=")||x.StartsWith("status=")));
   var frames=File.ReadLines(Path.Combine(result,"exchange.csv")).Skip(1).Select(x=>x.Split(';')).ToArray();
   var stream=frames.Where(x=>x[1]=="5").ToArray();
   var stats=lines.FirstOrDefault(x=>x.StartsWith("board="));
   if(stats!=null)msg.Text+="\nОбмен 6040    •    кадров "+frames.Length+"    •    рабочих "+stream.Length+"    •    совпало с 44D8 "+stream.Count(x=>x[5]==x[6])+"\n"+stats;
   var reset=lines.FirstOrDefault(x=>x.StartsWith("RST "));
   if(reset!=null)msg.Text+="\nПервый сброс    "+reset;
   var diag=File.ReadLines(Path.Combine(result,"diagnostics.csv")).Skip(1).Select(x=>x.Split(';')).ToArray();
   var lost=diag.FirstOrDefault(x=>x[0]=="lost");
   if(lost!=null)msg.Text+="\nПервая потеря HSI    такт "+lost[1]+"    PC "+lost[2]+"    FIFO "+lost[3];
   var before=diag.FirstOrDefault(x=>x[0]=="ff");
   if(before!=null&&reset!=null&&reset.StartsWith("RST "+before[2]+" "))msg.Text+="\nПеред сбросом    Timer2 "+before[9]+"    R1C "+before[10]+"    458A "+before[14];
   open.IsEnabled=true;
  };
  fileRun.Click+=(s,e)=>Safe(()=>{
   var p=Choose(false,"Motronic BIN|*.bin;*.dat","");if(p==null)return;
   var raw=File.ReadAllBytes(p);Require(raw.Length==32768||raw.Length==65536,"Требуется 32 или 64 КиБ");
   if(raw.Length==65536&&!raw.Take(32768).SequenceEqual(raw.Skip(32768))){var choice=MessageBox.Show(w,"Да — первый банк, Нет — второй.","Выбор банка",MessageBoxButton.YesNoCancel);if(choice==MessageBoxResult.Cancel)return;if(choice==MessageBoxResult.No)raw=raw.Skip(32768).ToArray();}
   try{ext=raw.Take(32768).ToArray();run(null);msg.Text=Path.GetFileName(p)+"\n"+msg.Text;}finally{ext=null;}
  });
  go.Click+=(s,e)=>Safe(()=>run(null));
  custom.Click+=(s,e)=>Safe(()=>{var p=Choose(false,"Сценарий VM59|*.csv","");if(p!=null)run(p);});
  open.Click+=(s,e)=>Safe(()=>Process.Start("explorer.exe","\""+result+"\""));
  w.ShowDialog();
 }
 void TestVM(){
  Load(banks["Стенд 2400"],"Стенд 2400");
  var b=File.ReadAllBytes(Path.Combine(Simulate(Directory.GetCurrentDirectory(),400,3000,null),"memory.bin"));
  Require(Directory.GetFiles(Directory.GetCurrentDirectory(),"exchange.csv",SearchOption.AllDirectories).Any(f=>File.ReadLines(f).Count()>400),"VM59 exchange");
  var testDir=Simulate(Directory.GetCurrentDirectory(),400,3000,null,null,5);
  Require(File.ReadAllLines(Path.Combine(testDir,"..","inputs.csv")).All(x=>!x.StartsWith("12063000;HSI;")),"VM59 gap");
  var delayed=Simulate(Directory.GetCurrentDirectory(),400,1500,null,null,6);
  Require(File.ReadLines(Path.Combine(delayed,"diagnostics.csv")).All(x=>!x.StartsWith("lost;")),"VM59 delayed HSI");
  Require(File.ReadLines(Path.Combine(delayed,"..","inputs.csv")).Contains("49500;HSI;1;1"),"VM59 delayed edge");
  Require(b[0x4c50]==100&&Word(b,0x457c)==506&&Word(b,140)==506&&(b[0x4006]&4)==0,"VM ADC 100");
 }
}
