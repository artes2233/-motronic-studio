using System;
using System.IO;
using System.IO.Ports;
using System.Linq;
using System.Collections.Generic;
using System.Globalization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Threading;

partial class Studio {
 Window onlineWin;
 SerialPort klinePort,aemPort;
 readonly List<byte> klineBuf=new List<byte>();
 readonly object klineLock=new object();
 readonly object aemLock=new object();
 string aemPartial="";
 double? lastAemAfr=null;
 DateTime lastAemTime=DateTime.MinValue;
 DispatcherTimer klineTimer;
 StreamWriter klineCsv;
 bool klineLiveEdit=true;
 bool mafDiv8=false;
 int lastAckCnt=-1;
 bool demoMode=false;
 int demoTick=0;
 byte demoRamActive=1,demoFlags=0,demoDtcCnt=0,demoAck=0;
 int lastTraceCell=-1;
 TextBlock klineStatus,klineReadOut,tuneStatus;
 Canvas oscCanvas;
 struct OscPoint { public double rpm,ti,ign,afrOrLam,load; }
 readonly List<OscPoint> oscData=new List<OscPoint>();
 Dictionary<string,TextBlock> klineVals=new Dictionary<string,TextBlock>();

 // Auto-tune state
 struct TuneSample {
  public DateTime ts;
  public int rpm,load,tps,ect,mafAdc,tiRaw,lamInt,flags;
  public double? afr;
 }
 readonly List<TuneSample> tuneHistory=new List<TuneSample>();
 readonly Dictionary<int,List<double>> tuneBins=new Dictionary<int,List<double>>();
 bool tuneActive=false;
 int prevTuneTps=-1,prevTuneRpm=-1;
 ComboBox tuneSourceBox,tuneTargetBox,aemPortBox;
 TextBox tuneAfrCruiseBox,tuneAfrLoadBox,tuneDelayBox,tuneMinHitsBox;
 CheckBox tuneSmoothBox;

 TextBlock modeBadge;

 Border MakeCard951(string title,string accentHex){
  var b=new Border{
   Background=ColorOf("#161E29"),
   BorderBrush=ColorOf("#273446"),
   BorderThickness=new Thickness(1),
   CornerRadius=new CornerRadius(6),
   Padding=new Thickness(10,8,10,8),
   Margin=new Thickness(0,0,0,8)
  };
  var sp=new StackPanel();
  sp.Children.Add(new TextBlock{
   Text=title,FontSize=11,FontWeight=FontWeights.Bold,
   Foreground=ColorOf(accentHex),Margin=new Thickness(0,0,0,6)
  });
  b.Child=sp;
  return b;
 }

 Button MakeBtn951(string text,string bgHex,string tip,Action onClick){
  var btn=new Button{
   Content=text,Background=ColorOf(bgHex),Foreground=Brushes.White,
   Padding=new Thickness(10,5,10,5),Margin=new Thickness(0,0,6,5),
   FontSize=12,FontWeight=FontWeights.SemiBold,Cursor=System.Windows.Input.Cursors.Hand,
   ToolTip=tip
  };
  btn.Click+=(s,e)=>Safe(onClick);
  return btn;
 }

 void UpdateModeBadge951(){
  if(modeBadge==null)return;
  if(demoMode){modeBadge.Text="● ДЕМО ЭБУ";modeBadge.Foreground=ColorOf("#C8ACFF");}
  else if(klinePort!=null&&klinePort.IsOpen){modeBadge.Text="● ONLINE 14400";modeBadge.Foreground=ColorOf("#5BE2BB");}
  else{modeBadge.Text="○ ОФФЛАЙН";modeBadge.Foreground=ColorOf("#8FA7C0");}
 }

 void OpenOnline951(){
  if(onlineWin!=null){onlineWin.Activate();return;}
  onlineWin=new Window{
   Owner=win,
   Title="Онлайн-настройка 951  •  Понятный стенд (K-Line 14400 + ШДК + Демо)",
   Width=940,Height=770,MinWidth=800,MinHeight=640,
   WindowStartupLocation=WindowStartupLocation.CenterOwner,
   Background=ColorOf("#0F141C"),Foreground=ColorOf("#EBF1FA"),
   FontFamily=new FontFamily("Segoe UI"),FontSize=13
  };
  var root=new DockPanel{Margin=new Thickness(12)};
  onlineWin.Content=root;

  // Header
  var hdr=new DockPanel{Margin=new Thickness(0,0,0,8)};
  DockPanel.SetDock(hdr,Dock.Top);root.Children.Add(hdr);
  modeBadge=new TextBlock{Text="○ НЕ ПОДКЛЮЧЕНО",FontSize=13,FontWeight=FontWeights.Bold,Foreground=ColorOf("#8FA7C0"),VerticalAlignment=VerticalAlignment.Center};
  DockPanel.SetDock(modeBadge,Dock.Right);hdr.Children.Add(modeBadge);
  hdr.Children.Add(new TextBlock{Text="Онлайн-настройка двигателя",FontSize=18,FontWeight=FontWeights.Bold,Foreground=ColorOf("#10B981"),VerticalAlignment=VerticalAlignment.Center});
  hdr.Children.Add(new TextBlock{Text="   •   M3.1 (7951) на 14400 бод",FontSize=12,Foreground=ColorOf("#8FA7C0"),VerticalAlignment=VerticalAlignment.Center});

  // Top sections container
  var topWrap=new StackPanel();
  DockPanel.SetDock(topWrap,Dock.Top);root.Children.Add(topWrap);

  // Quick 4-step guide
  var guideCard=new Border{
   Background=ColorOf("#132229"),
   BorderBrush=ColorOf("#1E5649"),
   BorderThickness=new Thickness(1),
   CornerRadius=new CornerRadius(6),
   Padding=new Thickness(10,7,10,7),
   Margin=new Thickness(0,0,0,8)
  };
  topWrap.Children.Add(guideCard);
  var gsp=new StackPanel();guideCard.Child=gsp;
  gsp.Children.Add(new TextBlock{
   Text="КАК ПОЛЬЗОВАТЬСЯ (4 ПРОСТЫХ ШАГА):",
   FontSize=11,FontWeight=FontWeights.Bold,Foreground=ColorOf("#6DE4BF"),Margin=new Thickness(0,0,0,3)
  });
  gsp.Children.Add(new TextBlock{
   Text="1. Выберите порт кабеля и нажмите «Подключить машину» (или «▶ Демо без машины» для проверки).   2. Нажмите «Включить правки на ходу (RAM ON)».
3. Запустите «Автонастройку» и прокатитесь, затем нажмите «Применить поправки».   4. Закройте окно и нажмите «Сохранить BIN для чипа».",
   FontSize=11,Foreground=ColorOf("#D4E4F4"),TextWrapping=TextWrapping.Wrap
  });

  // 1. Connection Card
  var connCard=MakeCard951("ШАГ 1. ПОДКЛЮЧЕНИЕ К МАШИНЕ (ИЛИ ДЕМО-РЕЖИМ)","#6DE4BF");
  topWrap.Children.Add(connCard);
  var connSp=(StackPanel)connCard.Child;
  var r1=new WrapPanel{Margin=new Thickness(0,0,0,4)};
  connSp.Children.Add(r1);
  var portBox=new ComboBox{Width=96,Margin=new Thickness(0,0,6,0),VerticalContentAlignment=VerticalAlignment.Center};
  aemPortBox=new ComboBox{Width=96,Margin=new Thickness(0,0,6,0),VerticalContentAlignment=VerticalAlignment.Center};
  Action refreshPorts=()=>{
   var ports=SerialPort.GetPortNames().OrderBy(x=>x).ToArray();
   portBox.ItemsSource=ports;aemPortBox.ItemsSource=ports;
   if(ports.Length>0&&portBox.SelectedItem==null)portBox.SelectedIndex=0;
   if(ports.Length>1&&aemPortBox.SelectedItem==null)aemPortBox.SelectedIndex=1;
  };
  refreshPorts();
  var btnConn=new Button{Content="Подключить машину (K-Line)",Background=ColorOf("#176B53"),Foreground=Brushes.White,Padding=new Thickness(10,5,10,5),Margin=new Thickness(0,0,8,0),FontWeight=FontWeights.SemiBold,ToolTip="Подключиться к ЭБУ через VAG KKL кабель (14400 бод)"};
  var btnAem=new Button{Content="Подключить ШДК (AEM)",Background=ColorOf("#244966"),Foreground=Brushes.White,Padding=new Thickness(10,5,10,5),Margin=new Thickness(0,0,6,0),FontWeight=FontWeights.SemiBold,ToolTip="Подключить широкополосный датчик кислорода AEM 30-0300 (9600 бод)"};
  var btnRef=MakeBtn951("↻ Найти порты","#253344","Обновить список доступных COM-портов",refreshPorts);
  var btnDemo=new Button{Content="▶ Демо без машины",Background=ColorOf("#5B3A6E"),Foreground=Brushes.White,Padding=new Thickness(10,5,10,5),Margin=new Thickness(4,0,0,0),FontWeight=FontWeights.SemiBold,ToolTip="Включить виртуальный двигатель для проверки всех графиков и автонастройки дома"};

  r1.Children.Add(new TextBlock{Text="Кабель K-Line:",VerticalAlignment=VerticalAlignment.Center,Margin=new Thickness(0,0,5,0),Foreground=ColorOf("#9CB3C9")});
  r1.Children.Add(portBox);r1.Children.Add(btnConn);
  r1.Children.Add(new TextBlock{Text="ШДК AEM:",VerticalAlignment=VerticalAlignment.Center,Margin=new Thickness(4,0,5,0),Foreground=ColorOf("#9CB3C9")});
  r1.Children.Add(aemPortBox);r1.Children.Add(btnAem);r1.Children.Add(btnRef);r1.Children.Add(btnDemo);

  var r1b=new WrapPanel{Margin=new Thickness(0,2,0,0)};
  connSp.Children.Add(r1b);
  var chkLive=new CheckBox{Content="Отправлять правки в ЭБУ сразу при изменении таблицы",IsChecked=true,Foreground=WhiteBrush951(),VerticalAlignment=VerticalAlignment.Center,Margin=new Thickness(0,0,14,0)};
  chkLive.Click+=(s,e)=>{klineLiveEdit=chkLive.IsChecked==true;};
  var chkMaf8=new CheckBox{Content="Шкала ДМРВ ÷8 (кг/ч)",IsChecked=false,Foreground=ColorOf("#8BE5CB"),VerticalAlignment=VerticalAlignment.Center,Margin=new Thickness(0,0,14,0)};
  chkMaf8.Click+=(s,e)=>{mafDiv8=chkMaf8.IsChecked==true;};
  var chkCsv=new CheckBox{Content="Записывать поездку в CSV-файл",IsChecked=false,Foreground=WhiteBrush951(),VerticalAlignment=VerticalAlignment.Center};
  r1b.Children.Add(chkLive);r1b.Children.Add(chkMaf8);r1b.Children.Add(chkCsv);

  // 2. ECU Memory & Diagnostics Card
  var cmdCard=MakeCard951("ШАГ 2. ПРАВКИ НА ХОДУ И ДИАГНОСТИКА ОШИБОК","#70BCFF");
  topWrap.Children.Add(cmdCard);
  var cmds=new WrapPanel();
  ((StackPanel)cmdCard.Child).Children.Add(cmds);
  cmds.Children.Add(MakeBtn951("Включить правки на ходу (RAM ON)","#176B53","ЭБУ начинает брать карты из ОЗУ — любые правки работают сразу на заведённом моторе",()=>SendCmd951(1,0)));
  cmds.Children.Add(MakeBtn951("Вернуть карты из чипа (ROM)","#8B5218","Безопасный откат: ЭБУ снова работает по картам из микросхемы ПЗУ",()=>SendCmd951(2,0)));
  cmds.Children.Add(MakeBtn951("Отправить все правки проекта в ЭБУ","#0E7490","Залить в ОЗУ все таблицы, которые вы уже изменили в главном окне",PushDiffsToRam951));
  cmds.Children.Add(MakeBtn951("Проверить ошибки (DTC)","#253344","Прочитать сохранённые ошибки двигателя из памяти ЭБУ",()=>SendRead951(0x4012,30)));
  cmds.Children.Add(MakeBtn951("Стереть ошибки","#384A61","Очистить таблицу ошибок ЭБУ (команда C3)",()=>SendCmd951(3,0)));
  cmds.Children.Add(MakeBtn951("Самообучение смеси (410E)","#253344","Посмотреть накопленные топливные адаптации по лямбде",()=>SendRead951(0x410E,12)));
  cmds.Children.Add(MakeBtn951("Сбросить самообучение","#384A61","Обнулить накопленные адаптации смеси (команда C4)",()=>SendCmd951(4,0)));
  cmds.Children.Add(MakeBtn951("Езда без ДМРВ (Alpha-N)","#5B3A6E","Принудительно переключить расчёт воздуха по педали газа и оборотам",()=>SendCmd951(5,1)));
  cmds.Children.Add(MakeBtn951("Обычный режим (по ДМРВ)","#384A61","Вернуть штатный расчёт воздуха по расходомеру ДМРВ",()=>SendCmd951(5,0)));
  cmds.Children.Add(MakeBtn951("Проверить память RAM","#253344","Прочитать первые 16 байт оперативной памяти калибровок",()=>SendRead951(0x5000,16)));

  // 3. Auto-tune Card
  var tuneCard=MakeCard951("ШАГ 3. АВТОНАСТРОЙКА СМЕСИ (САМА ПРАВИТ КАРТУ ПРИ ЕЗДЕ)","#FFB665");
  topWrap.Children.Add(tuneCard);
  var tuneStack=(StackPanel)tuneCard.Child;
  var tr1=new WrapPanel{Margin=new Thickness(0,0,0,5)};
  tuneStack.Children.Add(tr1);
  tuneSourceBox=new ComboBox{Width=195,Margin=new Thickness(0,0,8,0),VerticalContentAlignment=VerticalAlignment.Center};
  tuneSourceBox.ItemsSource=new[]{"По ШДК (AEM 30-0300)","По штатной лямбде (УДК)"};tuneSourceBox.SelectedIndex=0;
  tuneTargetBox=new ComboBox{Width=195,Margin=new Thickness(0,0,8,0),VerticalContentAlignment=VerticalAlignment.Center};
  tuneTargetBox.ItemsSource=new[]{"Кривая ДМРВ (0x6BFC)","Открытая карта в окне"};tuneTargetBox.SelectedIndex=0;
  tr1.Children.Add(new TextBlock{Text="Датчик:",VerticalAlignment=VerticalAlignment.Center,Foreground=ColorOf("#9CB3C9"),Margin=new Thickness(0,0,5,0)});
  tr1.Children.Add(tuneSourceBox);
  tr1.Children.Add(new TextBlock{Text="Что правим:",VerticalAlignment=VerticalAlignment.Center,Foreground=ColorOf("#9CB3C9"),Margin=new Thickness(0,0,5,0)});
  tr1.Children.Add(tuneTargetBox);

  var btnTuneStart=new Button{Content="▶ Начать сбор данных",Background=ColorOf("#176B53"),Foreground=Brushes.White,Padding=new Thickness(10,4,10,4),Margin=new Thickness(0,0,6,0),FontWeight=FontWeights.SemiBold};
  var btnTuneApply=MakeBtn951("✓ Применить поправки в ЭБУ","#0E7490","Записать собранные поправки в карту и сразу отправить в ОЗУ ЭБУ",ApplyAutoTune951);
  var btnTuneReset=new Button{Content="Очистить сбор",Background=ColorOf("#384A61"),Foreground=Brushes.White,Padding=new Thickness(8,4,8,4)};
  tr1.Children.Add(btnTuneStart);tr1.Children.Add(btnTuneApply);tr1.Children.Add(btnTuneReset);

  var tr2=new WrapPanel();
  tuneStack.Children.Add(tr2);
  tr2.Children.Add(new TextBlock{Text="AFR плавная езда:",VerticalAlignment=VerticalAlignment.Center,Foreground=ColorOf("#9CB3C9"),Margin=new Thickness(0,0,4,0)});
  tuneAfrCruiseBox=new TextBox{Text="14.7",Width=46,Margin=new Thickness(0,0,10,0)};tr2.Children.Add(tuneAfrCruiseBox);
  tr2.Children.Add(new TextBlock{Text="AFR разгон (газ в пол):",VerticalAlignment=VerticalAlignment.Center,Foreground=ColorOf("#9CB3C9"),Margin=new Thickness(0,0,4,0)});
  tuneAfrLoadBox=new TextBox{Text="12.8",Width=46,Margin=new Thickness(0,0,10,0)};tr2.Children.Add(tuneAfrLoadBox);
  tr2.Children.Add(new TextBlock{Text="Задержка выхлопа (мс):",VerticalAlignment=VerticalAlignment.Center,Foreground=ColorOf("#9CB3C9"),Margin=new Thickness(0,0,4,0)});
  tuneDelayBox=new TextBox{Text="200",Width=44,Margin=new Thickness(0,0,10,0)};tr2.Children.Add(tuneDelayBox);
  tr2.Children.Add(new TextBlock{Text="Мин. замеров:",VerticalAlignment=VerticalAlignment.Center,Foreground=ColorOf("#9CB3C9"),Margin=new Thickness(0,0,4,0)});
  tuneMinHitsBox=new TextBox{Text="5",Width=36,Margin=new Thickness(0,0,10,0)};tr2.Children.Add(tuneMinHitsBox);
  tuneSmoothBox=new CheckBox{Content="Сглаживать кривую ДМРВ",IsChecked=true,Foreground=WhiteBrush951(),VerticalAlignment=VerticalAlignment.Center};tr2.Children.Add(tuneSmoothBox);

  tuneStatus=new TextBlock{Text="Сбор выключен. Нажмите «Начать сбор данных» и плавно проедьте на разных оборотах.",FontSize=11,Foreground=ColorOf("#FFB665"),Margin=new Thickness(0,5,0,0)};
  tuneStack.Children.Add(tuneStatus);

  btnTuneStart.Click+=(s,e)=>{
   tuneActive=!tuneActive;
   btnTuneStart.Content=tuneActive?"⏸ Остановить сбор":"▶ Начать сбор данных";
   btnTuneStart.Background=ColorOf(tuneActive?"#A83232":"#176B53");
   if(tuneActive)tuneStatus.Text="Идёт сбор данных (мотор прогрет >=65°C, газ плавный)...";
  };
  btnTuneReset.Click+=(s,e)=>{
   tuneHistory.Clear();tuneBins.Clear();prevTuneTps=-1;prevTuneRpm=-1;
   tuneStatus.Text="Собранная статистика очищена.";
  };

  // Bottom Status + Read output
  var bot=new Border{Background=ColorOf("#161E29"),BorderBrush=ColorOf("#273446"),BorderThickness=new Thickness(1),CornerRadius=new CornerRadius(5),Padding=new Thickness(8,6,8,6),Margin=new Thickness(0,8,0,0)};
  DockPanel.SetDock(bot,Dock.Bottom);root.Children.Add(bot);
  var botSp=new StackPanel();bot.Child=botSp;
  klineReadOut=new TextBlock{FontFamily=new FontFamily("Consolas"),FontSize=12,Foreground=ColorOf("#FFB665"),TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,0,0,3),Text="Ответ от ЭБУ: —"};
  klineStatus=new TextBlock{FontSize=12,Foreground=ColorOf("#9CB3C9"),Text="Ожидание подключения. Нажмите «Подключить машину» или «▶ Демо без машины»."};
  botSp.Children.Add(klineReadOut);botSp.Children.Add(klineStatus);

  // 4. Live Oscilloscope
  var oscBorder=MakeCard951("ГРАФИК В РЕАЛЬНОМ ВРЕМЕНИ (ОСЦИЛЛОГРАФ)","#C8ACFF");
  oscBorder.Height=142;
  DockPanel.SetDock(oscBorder,Dock.Top);
  var oscSp=(StackPanel)oscBorder.Child;
  var oscLegend=new StackPanel{Orientation=Orientation.Horizontal,Margin=new Thickness(0,0,0,4)};
  oscLegend.Children.Add(new TextBlock{Text="━ Обороты   ",Foreground=ColorOf("#6DE4BF"),FontSize=11,FontWeight=FontWeights.SemiBold});
  oscLegend.Children.Add(new TextBlock{Text="━ Впрыск (мс)   ",Foreground=ColorOf("#FFB665"),FontSize=11,FontWeight=FontWeights.SemiBold});
  oscLegend.Children.Add(new TextBlock{Text="━ Зажигание (°)   ",Foreground=ColorOf("#C8ACFF"),FontSize=11,FontWeight=FontWeights.SemiBold});
  oscLegend.Children.Add(new TextBlock{Text="━ Смесь (AFR / λ)   ",Foreground=ColorOf("#FF6B8B"),FontSize=11,FontWeight=FontWeights.SemiBold});
  oscLegend.Children.Add(new TextBlock{Text="━ Нагрузка",Foreground=ColorOf("#70BCFF"),FontSize=11,FontWeight=FontWeights.SemiBold});
  oscSp.Children.Add(oscLegend);
  oscCanvas=new Canvas{Background=ColorOf("#0B0F15"),Height=86,ClipToBounds=true};
  oscSp.Children.Add(oscCanvas);
  oscCanvas.SizeChanged+=(o,e)=>DrawOsc951();
  root.Children.Add(oscBorder);

  // 5. Sensors Grid (Human-readable labels mapped to internal keys)
  var gridPanel=new WrapPanel{Margin=new Thickness(0,2,0,2)};
  root.Children.Add(new ScrollViewer{Content=gridPanel,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
  klineVals.Clear();
  string[,] sensorDefs={
   {"RPM","Обороты (об/мин)"},
   {"MAF кг/ч","Воздух ДМРВ (кг/ч)"},
   {"Ti_final (мс)","Впрыск форсунки (мс)"},
   {"IGN (°)","Зажигание (° ВМТ)"},
   {"AEM AFR","Смесь ШДК (AFR)"},
   {"λ-интегр.","Коррекция УДК (%)"},
   {"ECT °C","Темп. мотора (°C)"},
   {"IAT °C","Темп. воздуха (°C)"},
   {"VBAT (В)","Напряжение АКБ (В)"},
   {"TPS","Педаль газа (АЦП)"},
   {"LOAD","Нагрузка мотора"},
   {"MAF_ADC","Сигнал ДМРВ (АЦП)"},
   {"Режим RAM","Активная память"},
   {"АЛАРМ","Состояние / Предупр."},
   {"DTC 1215","Счётчик ошибок ДМРВ"},
   {"Адапт. 410E","Самообучение УДК"},
   {"maf_raw","ДМРВ (RAW)"},
   {"AlphaN","Аварийный воздух"},
   {"FLAGS 4006","Флаги ЭБУ"},
   {"UDK C2","Байт лямбды C2"},
   {"ACK","Счётчик команд"}
  };
  for(int i=0;i<sensorDefs.GetLength(0);i++){
   string key=sensorDefs[i,0],title=sensorDefs[i,1];
   var card=new Border{Background=ColorOf("#161E29"),BorderBrush=ColorOf("#243142"),BorderThickness=new Thickness(1),CornerRadius=new CornerRadius(6),Padding=new Thickness(9,5,9,5),Margin=new Thickness(0,0,6,6),Width=138};
   var sp=new StackPanel();
   sp.Children.Add(new TextBlock{Text=title,FontSize=10,Foreground=ColorOf("#8FA7C0")});
   var val=new TextBlock{Text="—",FontSize=15,FontFamily=new FontFamily("Consolas"),FontWeight=FontWeights.Bold,Foreground=ColorOf("#6DE4BF"),Margin=new Thickness(0,1,0,0)};
   sp.Children.Add(val);card.Child=sp;gridPanel.Children.Add(card);
   klineVals[key]=val;
  }

  onCommit=(prev,next)=>{
   if(klineLiveEdit&&IsOnlineOrDemo()){
    Safe(()=>SyncRangeToRam951(prev,next));
   }
  };

  btnConn.Click+=(s,e)=>Safe(()=>{
   if(klinePort!=null&&klinePort.IsOpen){
    CloseKline951();
    btnConn.Content="Подключить машину (K-Line)";btnConn.Background=ColorOf("#176B53");
   }else{
    string p=portBox.SelectedItem as string;
    Require(!String.IsNullOrEmpty(p),"Выберите COM-порт кабеля K-Line");
    OpenKline951(p,chkCsv.IsChecked==true);
    btnConn.Content="Отключить машину";btnConn.Background=ColorOf("#A83232");
   }
   UpdateModeBadge951();
  });

  btnAem.Click+=(s,e)=>Safe(()=>{
   if(aemPort!=null&&aemPort.IsOpen){
    CloseAem951();
    btnAem.Content="Подключить ШДК (AEM)";btnAem.Background=ColorOf("#244966");
   }else{
    string p=aemPortBox.SelectedItem as string;
    Require(!String.IsNullOrEmpty(p),"Выберите COM-порт датчика ШДК AEM");
    OpenAem951(p);
    btnAem.Content="Отключить ШДК";btnAem.Background=ColorOf("#A83232");
   }
  });

  btnDemo.Click+=(s,e)=>{
   demoMode=!demoMode;
   btnDemo.Content=demoMode?"⏸ Остановить Демо":"▶ Демо без машины";
   btnDemo.Background=ColorOf(demoMode?"#A83232":"#5B3A6E");
   klineStatus.Text=demoMode?"ДЕМО-РЕЖИМ: запущен виртуальный двигатель с эмуляцией УДК и ШДК AEM.":"Демо-режим остановлен.";
   UpdateModeBadge951();
  };
  klineTimer=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(35)};
  klineTimer.Tick+=(s,e)=>{if(demoMode)StepDemo951();else PollKline951();};
  klineTimer.Start();

  onlineWin.Closed+=(s,e)=>{
   onCommit=null;tuneActive=false;demoMode=false;
   if(klineTimer!=null){klineTimer.Stop();klineTimer=null;}
   CloseKline951();CloseAem951();
   onlineWin=null;modeBadge=null;
  };
  onlineWin.Show();
 }

 Brush WhiteBrush951(){return Brushes.White;}

 void OpenAem951(string portName){
  CloseAem951();
  lock(aemLock){aemPartial="";lastAemAfr=null;}
  aemPort=new SerialPort(portName,9600,Parity.None,8,StopBits.One){ReadTimeout=50};
  aemPort.DataReceived+=(s,e)=>{
   try{
    string chunk=aemPort.ReadExisting();
    if(String.IsNullOrEmpty(chunk))return;
    lock(aemLock){
     aemPartial+=chunk;
     int nl;
     while((nl=aemPartial.IndexOf('\n'))>=0){
      string line=aemPartial.Substring(0,nl).Trim();
      aemPartial=aemPartial.Substring(nl+1);
      double v;
      if(double.TryParse(line,NumberStyles.Float,CultureInfo.InvariantCulture,out v)&&v>=8.0&&v<=25.0){
       lastAemAfr=v;lastAemTime=DateTime.UtcNow;
      }
     }
    }
   }catch{}
  };
  aemPort.Open();
  klineStatus.Text="ШДК AEM подключён ("+portName+", 9600 8N1).";
 }

 void CloseAem951(){
  if(aemPort!=null){try{if(aemPort.IsOpen)aemPort.Close();aemPort.Dispose();}catch{}aemPort=null;}
 }

 void OpenKline951(string portName,bool writeCsv){
  CloseKline951();
  lock(klineLock){klineBuf.Clear();}
  klinePort=new SerialPort(portName,14400,Parity.None,8,StopBits.One){ReadTimeout=50,WriteTimeout=200};
  klinePort.DataReceived+=(s,e)=>{
   try{
    int n=klinePort.BytesToRead;if(n<=0)return;
    var tmp=new byte[n];int r=klinePort.Read(tmp,0,n);
    lock(klineLock){for(int i=0;i<r;i++)klineBuf.Add(tmp[i]);}
   }catch{}
  };
  klinePort.Open();
  if(writeCsv){
   string dir=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"Logs951");
   Directory.CreateDirectory(dir);
   string fn=Path.Combine(dir,"log951_"+DateTime.Now.ToString("yyyyMMdd_HHmmss")+".csv");
   klineCsv=new StreamWriter(fn,false,System.Text.Encoding.UTF8);
   klineCsv.WriteLine("utc;rpm;maf_raw;alphan;ti_ms;maf_adc;load;tps;ect_c;iat_c;vbat;ign_deg;d9;lambda_int;flags4006;c2;ram_active;dtc_46c6;ack;aem_afr");
  }
  klineStatus.Text="Подключено к "+portName+" (14400 8N1). Ожидание кадров AA 55...";
 }

 void CloseKline951(){
  if(klineCsv!=null){try{klineCsv.Flush();klineCsv.Close();}catch{}klineCsv=null;}
  if(klinePort!=null){try{if(klinePort.IsOpen)klinePort.Close();klinePort.Dispose();}catch{}klinePort=null;}
  if(klineStatus!=null)klineStatus.Text="Отключено.";
 }

 bool IsOnlineOrDemo(){return demoMode||(klinePort!=null&&klinePort.IsOpen);}
 void SendBytes951(byte[] pkt){
  if(demoMode){demoAck++;return;}
  Require(klinePort!=null&&klinePort.IsOpen,"K-Line не подключён");
  klinePort.Write(pkt,0,pkt.Length);
 }

 void SendWrite951(int ramAddr,byte val){
  Require(ramAddr>=0x5000&&ramAddr<=0x5F9B,"Адрес вне RAM-области 0x5000..0x5F9B");
  byte lo=(byte)(ramAddr&0xFF),hi=(byte)((ramAddr>>8)&0xFF);
  byte crc=(byte)(0x57^lo^hi^val);
  SendBytes951(new byte[]{0x57,lo,hi,val,crc});
 }

 void SendBlock951(int ramAddr,byte[] data,int offset,int len){
  Require(len>=1&&len<=32,"Длина блока 1..32");
  Require(ramAddr>=0x5000&&(ramAddr+len-1)<=0x5F9B,"Блок вне 0x5000..0x5F9B");
  byte lo=(byte)(ramAddr&0xFF),hi=(byte)((ramAddr>>8)&0xFF),ln=(byte)len;
  byte crc=(byte)(0x42^lo^hi^ln);
  var pkt=new byte[5+len];
  pkt[0]=0x42;pkt[1]=lo;pkt[2]=hi;pkt[3]=ln;
  for(int i=0;i<len;i++){byte v=data[offset+i];pkt[4+i]=v;crc^=v;}
  pkt[4+len]=crc;
  SendBytes951(pkt);
 }

 void SendCmd951(byte cmd,byte arg){
  if(demoMode){
   if(cmd==1)demoRamActive=1;
   else if(cmd==2)demoRamActive=0;
   else if(cmd==3){demoDtcCnt=0;demoFlags=(byte)(demoFlags&~4);}
   else if(cmd==5){demoFlags=arg!=0?(byte)(demoFlags|4):(byte)(demoFlags&~4);}
   demoAck++;
   klineStatus.Text=String.Format("ДЕМО: выполнена команда C{0} (arg={1})",cmd,arg);
   return;
  }
  byte crc=(byte)(0x43^cmd^arg);
  SendBytes951(new byte[]{0x43,cmd,arg,crc});
  klineStatus.Text=String.Format("Отправлена команда C{0} (arg={1})",cmd,arg);
 }

 void SendRead951(int addr,int len){
  Require(len>=1&&len<=32,"Длина чтения 1..32");
  if(demoMode){
   var d=new byte[len];
   if(addr==0x4012&&len>=6){
    if((demoFlags&4)!=0){d[0]=41;d[1]=0x10;d[2]=120;d[3]=45;d[4]=201;d[5]=0;}
   }else if(addr==0x410E&&len>=12){
    short[] v={-120,45,80,-60,110,15};
    for(int i=0;i<6;i++){d[i*2]=(byte)(v[i]&0xFF);d[i*2+1]=(byte)((v[i]>>8)&0xFF);}
   }else if(addr>=0x5000&&addr<=0x5F9B&&work!=null){
    for(int i=0;i<len&&(0x6A00+(addr-0x5000)+i)<work.Length;i++)d[i]=work[0x6A00+(addr-0x5000)+i];
   }
   HandleReadResp951(addr,d);
   return;
  }
  byte lo=(byte)(addr&0xFF),hi=(byte)((addr>>8)&0xFF),ln=(byte)len;
  byte crc=(byte)(0x52^lo^hi^ln);
  SendBytes951(new byte[]{0x52,lo,hi,ln,crc});
 }

 void SyncRangeToRam951(byte[] oldImg,byte[] newImg){
  int i=0x6A00;
  int sent=0;
  while(i<=0x799B){
   if(oldImg[i]==newImg[i]){i++;continue;}
   int start=i;
   while(i<=0x799B&&(i-start)<32&&(oldImg[i]!=newImg[i]||(i+1<=0x799B&&oldImg[i+1]!=newImg[i+1])))i++;
   int len=i-start;
   int ramAddr=0x5000+(start-0x6A00);
   if(len==1)SendWrite951(ramAddr,newImg[start]);
   else SendBlock951(ramAddr,newImg,start,len);
   sent+=len;
  }
  if(sent>0&&klineStatus!=null)klineStatus.Text=String.Format("Онлайн-запись в RAM: {0} байт",sent);
 }

 void PushDiffsToRam951(){
  Require(IsOnlineOrDemo(),"Сначала подключите K-Line 14400 или включите Демо");
  SyncRangeToRam951(basis,work);
 }

 void StepDemo951(){
  demoTick++;
  double phase=(demoTick%240)/240.0;
  double rpm,load,tps,mafAdc,ectC,afr;
  if(phase<0.25){
   rpm=820+40*Math.Sin(demoTick*0.15);load=32;tps=2;mafAdc=44;ectC=78+phase*40;afr=14.7+0.3*Math.Sin(demoTick*0.2);
  }else if(phase<0.65){
   double k=(phase-0.25)/0.40;
   rpm=1400+k*2600;load=45+k*55;tps=12+k*38;mafAdc=62+k*80;ectC=89;afr=14.5+0.6*Math.Sin(demoTick*0.12);
  }else{
   double k=(phase-0.65)/0.35;
   rpm=3600+k*2500;load=120+k*55;tps=65+k*33;mafAdc=148+k*75;ectC=91;afr=12.6+(k>0.82?1.4:0.0);
  }
  lock(aemLock){lastAemAfr=afr;lastAemTime=DateTime.UtcNow;}
  int rpmRaw=(int)(rpm*4);
  int mafRaw=(int)(mafAdc*2.8);
  int tiRaw=(int)((1.6+load*0.085)/0.002);
  int ectRaw=(int)((ectC+48.0)/0.75);
  int iatRaw=(int)((32.0+48.0)/0.75);
  int vbatRaw=(int)(13.8/0.068);
  int ignRaw=(int)((28.0-load*0.09+22.5)/0.75);
  int lamInt=32768+(int)(900*Math.Sin(demoTick*0.18));
  byte[] pkt=new byte[26];
  pkt[0]=0xAA;pkt[1]=0x55;
  pkt[2]=(byte)(rpmRaw&0xFF);pkt[3]=(byte)(rpmRaw>>8);
  pkt[4]=(byte)(mafRaw&0xFF);pkt[5]=(byte)(mafRaw>>8);
  pkt[6]=(byte)(mafRaw&0xFF);pkt[7]=(byte)(mafRaw>>8);
  pkt[8]=(byte)(tiRaw&0xFF);pkt[9]=(byte)(tiRaw>>8);
  pkt[10]=(byte)mafAdc;pkt[11]=(byte)load;pkt[12]=(byte)tps;pkt[13]=(byte)ectRaw;
  pkt[14]=(byte)iatRaw;pkt[15]=(byte)vbatRaw;pkt[16]=(byte)ignRaw;pkt[17]=128;
  pkt[18]=(byte)(lamInt&0xFF);pkt[19]=(byte)(lamInt>>8);
  pkt[20]=demoFlags;pkt[21]=0x04;pkt[22]=demoRamActive;pkt[23]=demoDtcCnt;pkt[24]=demoAck;
  int sum=0;for(int i=2;i<25;i++)sum+=pkt[i];pkt[25]=(byte)(sum&0xFF);
  HandleTelem951(pkt);
 }

 void PollKline951(){
  byte[] raw;
  lock(klineLock){
   if(klineBuf.Count==0)return;
   raw=klineBuf.ToArray();
   klineBuf.Clear();
  }
  var list=new List<byte>(raw);
  while(list.Count>=4){
   int idx=-1;
   for(int i=0;i<list.Count-1;i++){
    if(list[i]==0xAA&&(list[i+1]==0x55||list[i+1]==0x5B)){idx=i;break;}
   }
   if(idx<0){
    byte last=list[list.Count-1];list.Clear();if(last==0xAA)list.Add(last);break;
   }
   if(idx>0)list.RemoveRange(0,idx);
   if(list.Count<2)break;

   if(list[1]==0x55){
    if(list.Count<26)break;
    int sum=0;for(int i=2;i<25;i++)sum+=list[i];
    if((sum&0xFF)==list[25]){
     HandleTelem951(list.GetRange(0,26).ToArray());
     list.RemoveRange(0,26);
    }else{
     list.RemoveRange(0,2);
    }
   }else{
    if(list.Count<6)break;
    int rlen=list[4];
    if(rlen<1||rlen>32){list.RemoveRange(0,2);continue;}
    int total=6+rlen;
    if(list.Count<total)break;
    int sum=0;for(int i=2;i<total-1;i++)sum+=list[i];
    if((sum&0xFF)==list[total-1]){
     int raddr=list[2]|(list[3]<<8);
     var data=list.GetRange(5,rlen).ToArray();
     HandleReadResp951(raddr,data);
     list.RemoveRange(0,total);
    }else{
     list.RemoveRange(0,2);
    }
   }
  }
  if(list.Count>0)lock(klineLock){klineBuf.InsertRange(0,list);}
 }

 void HandleTelem951(byte[] p){
  int rpmRaw=p[2]|(p[3]<<8);
  int mafRaw=p[4]|(p[5]<<8);
  int alphaN=p[6]|(p[7]<<8);
  int tiRaw=p[8]|(p[9]<<8);
  int mafAdc=p[10],load=p[11],tps=p[12],ect=p[13],iat=p[14],vbat=p[15],ign=p[16],d9=p[17];
  int lamInt=p[18]|(p[19]<<8);
  int flags=p[20],c2=p[21],ramAct=p[22],dtcCnt=p[23],ack=p[24];

  double rpm=rpmRaw/4.0;
  double mafKgh=mafRaw/(mafDiv8?8.0:4.0);
  double tiMs=tiRaw*0.002;
  double ectC=ect*0.75-48.0;
  double iatC=iat*0.75-48.0;
  double vbatV=vbat*0.068;
  double ignDeg=ign*0.75-22.5;

  double? curAfr=null;
  lock(aemLock){
   if(lastAemAfr.HasValue&&(DateTime.UtcNow-lastAemTime).TotalMilliseconds<=350)curAfr=lastAemAfr;
  }

  klineVals["RPM"].Text=rpm.ToString("0");
  klineVals["MAF кг/ч"].Text=mafKgh.ToString("0.0");
  klineVals["maf_raw"].Text=mafRaw.ToString();
  klineVals["AlphaN"].Text=alphaN.ToString();
  klineVals["Ti_final (мс)"].Text=tiMs.ToString("0.000");
  klineVals["MAF_ADC"].Text=mafAdc.ToString();
  klineVals["LOAD"].Text=load.ToString();
  klineVals["TPS"].Text=tps.ToString();
  klineVals["ECT °C"].Text=ectC.ToString("0.0");
  klineVals["IAT °C"].Text=iatC.ToString("0.0");
  klineVals["VBAT (В)"].Text=vbatV.ToString("0.00");
  klineVals["IGN (°)"].Text=ignDeg.ToString("0.0");
  klineVals["AEM AFR"].Text=curAfr.HasValue?curAfr.Value.ToString("0.00"):"—";
  klineVals["λ-интегр."].Text=String.Format("{0:+0.0;-0.0;0.0}%",(lamInt-32768)/327.68);
  klineVals["FLAGS 4006"].Text="0x"+flags.ToString("X2");
  klineVals["UDK C2"].Text="0x"+c2.ToString("X2");
  klineVals["Режим RAM"].Text=ramAct==1?"RAM ON":"ROM";
  klineVals["Режим RAM"].Foreground=ColorOf(ramAct==1?"#5BE2BB":"#FFB363");
  klineVals["DTC 1215"].Text=dtcCnt+"/201"+((flags&4)!=0?" AN":"");
  klineVals["ACK"].Text=ack.ToString();
  if(lastAckCnt>=0&&ack!=lastAckCnt)klineStatus.Text="Команда подтверждена ЭБУ (ACK="+ack+")";
  lastAckCnt=ack;

  if(klineCsv!=null){
   klineCsv.WriteLine(String.Format(CultureInfo.InvariantCulture,
    "{0};{1:0};{2};{3};{4:0.000};{5};{6};{7};{8:0.0};{9:0.0};{10:0.00};{11:0.0};{12};{13};0x{14:X2};0x{15:X2};{16};{17};{18};{19}",
    DateTime.UtcNow.ToString("O"),rpm,mafRaw,alphaN,tiMs,mafAdc,load,tps,ectC,iatC,vbatV,ignDeg,d9,lamInt,flags,c2,ramAct,dtcCnt,ack,curAfr.HasValue?curAfr.Value.ToString("0.00",CultureInfo.InvariantCulture):""));
  }

  CheckAlarms951(rpm,load,tps,ectC,vbatV,flags,curAfr);
  oscData.Add(new OscPoint{rpm=rpm,ti=tiMs,ign=ignDeg,afrOrLam=curAfr.HasValue?curAfr.Value:(lamInt/3276.8),load=load});
  while(oscData.Count>180)oscData.RemoveAt(0);
  DrawOsc951();
  if(tuneActive)CollectAutoTuneSample951((int)rpm,load,tps,(int)ectC,mafAdc,tiRaw,lamInt,flags,curAfr);
  TraceLiveMap951(rpmRaw/4,load,tps,ect,iat,vbat,mafAdc);
 }

 string DecodeDtcKey951(int key){
  switch(key){
   case 200:return "1211 (ЭБУ)";
   case 41:return "1215 (ДМРВ)";
   case 46:case 100:return "1218 (Выход/зажиг.)";
   case 78:return "1223 (ДТОЖ)";
   case 77:return "1224 (ДТВ)";
   case 48:return "1237";
   case 18:return "1238/1283";
   case 32:return "1254";
   case 5:return "1255";
   case 33:return "1256";
   case 1:return "1261 (Бензонасос)";
   case 29:case 2:return "1262 (РХХ)";
   case 37:return "1264 (Подогрев ДК)";
   case 8:return "1265 (MIL)";
   case 55:return "1271";
   case 26:return "1281 (Питание ЭБУ)";
   case 202:return "1282";
   case 6:return "1283";
   default:return "KEY_"+key;
  }
 }

 void HandleReadResp951(int raddr,byte[] data){
  if(raddr==0x4012&&data.Length>=6){
   var found=new List<string>();
   for(int i=0;i+5<data.Length;i+=6){
    int key=data[i],flg=data[i+1],v1=data[i+2],v2=data[i+3];
    int cnt=data[i+4]|(data[i+5]<<8);
    if(key!=0)found.Add(String.Format("{0} [flg=0x{1:X2} v={2}/{3} cnt={4}]",DecodeDtcKey951(key),flg,v1,v2,cnt));
   }
   klineReadOut.Text=found.Count==0?"DTC (0x4012): активных ошибок нет.":"DTC (0x4012): "+String.Join(" | ",found);
   return;
  }
  if(raddr==0x410E&&data.Length>=12){
   var vals=new List<string>();
   for(int i=0;i<12;i+=2){
    short sv=(short)(data[i]|(data[i+1]<<8));
    vals.Add(sv.ToString());
   }
   string txt=String.Join(" / ",vals);
   if(klineVals.ContainsKey("Адапт. 410E"))klineVals["Адапт. 410E"].Text=vals[0]+"/"+vals[3];
   klineReadOut.Text="Адаптации УДК 410E..4119 (int16): "+txt;
   return;
  }
  klineReadOut.Text=String.Format("Ответ 'R' 0x{0:X4} ({1}B): {2}",raddr,data.Length,BitConverter.ToString(data).Replace("-"," "));
 }

 void CheckAlarms951(double rpm,int load,int tps,double ectC,double vbatV,int flags,double? curAfr){
  var alarms=new List<string>();
  if(ectC>102.0)alarms.Add("ПЕРЕГРЕВ");
  if(rpm>500&&vbatV<12.0)alarms.Add("НИЗК. АКБ");
  if((flags&4)!=0)alarms.Add("ALPHA-N (1215)");
  if(curAfr.HasValue&&((load>=110&&curAfr.Value>13.8)||(tps>25&&curAfr.Value>16.0)))alarms.Add("БЕДНАЯ!");
  if(!klineVals.ContainsKey("АЛАРМ"))return;
  var tb=klineVals["АЛАРМ"];
  if(alarms.Count>0){
   tb.Text=String.Join("!",alarms);
   tb.Foreground=ColorOf("#FF5A5A");
  }else{
   tb.Text="OK";
   tb.Foreground=ColorOf("#5BE2BB");
  }
 }

 void DrawOsc951(){
  if(oscCanvas==null||oscData.Count<2)return;
  double w=oscCanvas.ActualWidth,h=oscCanvas.ActualHeight;
  if(w<40||h<30)return;
  oscCanvas.Children.Clear();
  Func<OscPoint,double>[] fns={
   q=>q.rpm,
   q=>q.ti,
   q=>q.ign,
   q=>q.afrOrLam,
   q=>q.load
  };
  string[] cols={"#6DE4BF","#FFB665","#C8ACFF","#FF6B8B","#70BCFF"};
  for(int c=0;c<5;c++){
   var fn=fns[c];
   double min=1e9,max=-1e9;
   for(int i=0;i<oscData.Count;i++){double v=fn(oscData[i]);if(v<min)min=v;if(v>max)max=v;}
   if(Math.Abs(max-min)<1e-6){max=min+1.0;}
   var geom=new StreamGeometry();
   using(var g=geom.Open()){
    for(int i=0;i<oscData.Count;i++){
     double x=i*(w-4)/179.0+2;
     double y=h-4-(fn(oscData[i])-min)/(max-min)*(h-8);
     var pt=new Point(x,y);
     if(i==0)g.BeginFigure(pt,false,false);else g.LineTo(pt,true,false);
    }
   }
   geom.Freeze();
   oscCanvas.Children.Add(new System.Windows.Shapes.Path{Data=geom,Stroke=ColorOf(cols[c]),StrokeThickness=1.6});
  }
 }

 int ResolveMapCellIdx951(Map m,int rpm,int load,int tps,int ect,int iat,int vbat,int mafAdc){
  if(m==null)return -1;
  if(m.id==0)return mafAdc;
  if(m.id<0)return -1;
  Func<string,int> regVal=ax=>{
   if(ax=="CD"||ax=="C9"||ax=="CA"||ax=="3C"||ax=="92")return Math.Max(0,Math.Min(255,rpm/40));
   if(ax=="D2"||ax=="D3")return load;
   if(ax=="CB")return tps;
   if(ax=="D4")return ect;
   if(ax=="D0")return iat;
   if(ax=="D5")return vbat;
   return -1;
  };
  var axes=m.axes.Split('/');
  int vx=regVal(axes[0]);
  if(vx<0)return -1;
  var xs=Axis(m.header);
  int r=0,bestX=9999;
  for(int i=0;i<xs.Length;i++){int d=Math.Abs(xs[i]-vx);if(d<bestX){bestX=d;r=i;}}
  if(m.y>1&&axes.Length>1){
   int vy=regVal(axes[1]);
   if(vy<0)return -1;
   var ys=Axis(m.header+2+m.x);
   int c=0,bestY=9999;
   for(int j=0;j<ys.Length;j++){int d=Math.Abs(ys[j]-vy);if(d<bestY){bestY=d;c=j;}}
   return r*m.y+c;
  }
  return r;
 }

 void CollectAutoTuneSample951(int rpm,int load,int tps,int ectC,int mafAdc,int tiRaw,int lamInt,int flags,double? curAfr){
  bool steady=ectC>=65&&tiRaw>0&&rpm>=650;
  if(prevTuneTps>=0&&(Math.Abs(tps-prevTuneTps)>3||Math.Abs(rpm-prevTuneRpm)>160))steady=false;
  prevTuneTps=tps;prevTuneRpm=rpm;
  if(!steady)return;

  var now=DateTime.UtcNow;
  tuneHistory.Add(new TuneSample{ts=now,rpm=rpm,load=load,tps=tps,ect=ectC,mafAdc=mafAdc,tiRaw=tiRaw,lamInt=lamInt,flags=flags,afr=curAfr});
  while(tuneHistory.Count>400)tuneHistory.RemoveAt(0);

  bool useWbo=tuneSourceBox.SelectedIndex==0;
  int delayMs=0;int.TryParse(tuneDelayBox.Text,out delayMs);
  double afrCruise=14.7,afrLoad=12.8;
  double.TryParse(tuneAfrCruiseBox.Text.Replace(',','.'),NumberStyles.Float,CultureInfo.InvariantCulture,out afrCruise);
  double.TryParse(tuneAfrLoadBox.Text.Replace(',','.'),NumberStyles.Float,CultureInfo.InvariantCulture,out afrLoad);

  TuneSample srcSample=tuneHistory[tuneHistory.Count-1];
  double factor=1.0;
  if(useWbo){
   if(!curAfr.HasValue)return;
   // Pair current AFR with ECU operating point delayMs earlier
   DateTime targetTs=now.AddMilliseconds(-Math.Max(0,delayMs));
   int bestIdx=-1;double bestDiff=1e9;
   for(int i=tuneHistory.Count-1;i>=0;i--){
    double d=Math.Abs((tuneHistory[i].ts-targetTs).TotalMilliseconds);
    if(d<bestDiff){bestDiff=d;bestIdx=i;}
   }
   if(bestIdx<0||bestDiff>250)return;
   srcSample=tuneHistory[bestIdx];
   double targetAfr=(srcSample.load>=110||srcSample.tps>=110)?afrLoad:afrCruise;
   factor=curAfr.Value/Math.Max(8.0,targetAfr);
  }else{
   // UDK mode: closed-loop lambda integrator (0x44EA centered at 32768)
   if(lamInt==32768||(flags&4)!=0)return;
   factor=lamInt/32768.0;
  }
  if(factor<0.75||factor>1.30)return;

  int binIdx=-1;
  if(tuneTargetBox.SelectedIndex==0){
   binIdx=srcSample.mafAdc;
  }else{
   if(map==null||map.id<0||map.locked)return;
   binIdx=ResolveMapCellIdx951(map,srcSample.rpm,srcSample.load,srcSample.tps,srcSample.ect,128,198,srcSample.mafAdc);
  }
  if(binIdx<0)return;
  List<double> list;
  if(!tuneBins.TryGetValue(binIdx,out list)){list=new List<double>();tuneBins[binIdx]=list;}
  list.Add(factor);
  tuneStatus.Text=String.Format("Собрано: {0} ячеек ({1} кадров) • последний коэфф. {2:+0.0;-0.0;0.0}%",
   tuneBins.Count,tuneBins.Values.Sum(x=>x.Count),(factor-1.0)*100.0);
 }

 void ApplyAutoTune951(){
  Map targetMap=tuneTargetBox.SelectedIndex==0?all[0]:map;
  Require(targetMap!=null&&targetMap.id>=0&&!targetMap.locked,"Выбери редактируемую карту в главном окне");
  int minHits=5;int.TryParse(tuneMinHitsBox.Text,out minHits);if(minHits<1)minHits=1;

  var factors=new Dictionary<int,double>();
  foreach(var kv in tuneBins){
   if(kv.Value.Count>=minHits){
    double avg=kv.Value.Average();
    avg=Math.Max(0.85,Math.Min(1.15,avg));
    factors[kv.Key]=avg;
   }
  }
  Require(factors.Count>0,"Недостаточно данных (нужно >= "+minHits+" кадров на ячейку).");

  byte[] next=Clone(work);
  int maxV=targetMap.Step==2?65535:255;
  int changed=0;
  foreach(var kv in factors){
   int oldV=targetMap.Read(work,kv.Key);
   int newV=Math.Max(1,Math.Min(maxV,(int)Math.Round(oldV*kv.Value,MidpointRounding.AwayFromZero)));
   if(newV!=oldV){targetMap.Put(next,kv.Key,newV);changed++;}
  }

  if(tuneSmoothBox.IsChecked==true&&targetMap.id==0&&changed>0){
   var sm=Clone(next);
   for(int i=1;i<255;i++){
    if(factors.ContainsKey(i)){
     int v=(targetMap.Read(next,i-1)+2*targetMap.Read(next,i)+targetMap.Read(next,i+1)+2)/4;
     targetMap.Put(sm,i,Math.Max(1,Math.Min(maxV,v)));
    }
   }
   next=sm;
  }
  Commit(next);
  tuneStatus.Text=String.Format("Применено: {0} ячеек в «{1}»{2}",changed,targetMap.name,(IsOnlineOrDemo()&&klineLiveEdit?" и отправлено в RAM":""));
 }

 void TraceLiveMap951(int rpm,int load,int tps,int ect,int iat,int vbat,int mafAdc){
  if(map==null||grid==null||grid.Items.Count==0)return;
  int idx=ResolveMapCellIdx951(map,rpm,load,tps,ect,iat,vbat,mafAdc);
  if(idx>=0&&idx<map.Len&&idx!=lastTraceCell){
   lastTraceCell=idx;
   int row=idx/cols,col=idx%cols;
   if(row<grid.Items.Count&&col<grid.Columns.Count){
    selecting=true;grid.SelectedCells.Clear();
    grid.SelectedCells.Add(new DataGridCellInfo(grid.Items[row],grid.Columns[col]));
    grid.ScrollIntoView(grid.Items[row],grid.Columns[col]);
    selecting=false;
   }
  }
 }
}
