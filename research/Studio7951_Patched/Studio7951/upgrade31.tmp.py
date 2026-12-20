from pathlib import Path
def replace(p,a,b):
 f=Path(p);s=f.read_text('utf8');assert a in s,a;f.write_text(s.replace(a,b),'utf8')
Path('Studio31.xaml').write_text(Path('Studio3.xaml').read_text().replace('Motronic Studio 3','Motronic Studio 3.1').replace('<TextBlock Text="Бит 2   •   C61B → C620" Foreground="#9CB3C9" Margin="0,5"/>','<CheckBox Name="freeze" Foreground="White" Margin="0,5" Content="Стоп накопления 410E–4118" ToolTip="6AD2 = 255. Не стирает старые значения. Коррекция 44EA остаётся."/>'))
replace('build.py','MotronicStudio3.exe','MotronicStudio31.exe')
replace('Studio.cs','Studio3.xaml','Studio31.xaml')
replace('Studio.cs','guard=true;trim.IsChecked','''guard=true;
  C<CheckBox>("freeze").IsChecked=work[0x6ad2]==255;
  C<CheckBox>("freeze").IsEnabled=(work[0x6af8]&4)!=0;
  trim.IsChecked''')
replace('Studio.cs','  lambda.Click+=','''  C<CheckBox>("freeze").Click+=(s,e)=>{
   if(guard)return;
   bool stop=work[0x6ad2]!=255;
   C<CheckBox>("freeze").IsChecked=!stop;
   var next=AdaptMode(work,basis,stop);
   if(Ask("Изменить 6AD2 с "+work[0x6ad2]+" на "+next[0x6ad2]+"?\\n"+(stop?"Блокируется накопление 410E–4118 через CBB3. Старые значения, сбросы и 44EA остаются.":"Вернётся порог базы (168 при базе 255). Для возврата к собственной правке используй отмену.")+"\\nРежим проверен только в модели 7951."))Safe(()=>{Commit(next);if(map.pos==0x6ad2)C<TextBox>("value").Text=work[0x6ad2].ToString();});
  };
  lambda.Click+=''')
replace('Studio.cs',' void Commit(byte[] b)', ''' static byte[] AdaptMode(byte[] image,byte[] source,bool stop){
  var next=(byte[])image.Clone();
  next[0x6ad2]=stop?(byte)255:source[0x6ad2]==255?(byte)168:source[0x6ad2];
  return next;
 }
 void Commit(byte[] b)''')
replace('Studio.cs','   Seal(work);','''   Seal(work);
   var enabled=Clone(work);enabled[0x6af8]|=4;
   var blocked=AdaptMode(enabled,basis,true);
   Require(Seal(blocked)[0x6ad2]==255&&AdaptMode(blocked,basis,false).SequenceEqual(enabled),"adapt switch");
   Commit(blocked);Require(C<CheckBox>("freeze").IsChecked==true&&lambda.IsChecked==true,"mode");
   History(past,future);Require(work.SequenceEqual(basis),"mode undo");''')
replace('Studio.cs','UDK chart OK','UDK chart + adaptation switch OK')
replace('Logs.cs','public double time;', 'public int b7=-1,c1=-1,c2=-1,c5=-1,bd=-1; public double time;')
replace('Logs.cs','  string revision=null','''  int[] regs="reg_b7 reg_c1 reg_c2 reg_c5 reg_bd".Split(' ').Select(k=>Array.IndexOf(h,k)).ToArray();
  string revision=null''')
replace('Logs.cs','   Require(s.data.Count==0','''   Func<int,int> reg=i=>regs[i]<0||r[regs[i]]==""?-1:byte.Parse(r[regs[i]],CultureInfo.InvariantCulture);
   q.b7=reg(0);q.c1=reg(1);q.c2=reg(2);q.c5=reg(3);q.bd=reg(4);
   Require(s.data.Count==0''')
replace('Logs.cs',' void ChooseLog()', ''' static string OxygenState(Sample q){
  bool known=q.b7>=0&&q.c1>=0&&q.c5>=0;
  bool ok=known&&(q.b7&96)==64&&(q.c1&167)==39&&(q.c5&66)==0&&(q.b6&4)==0;
  string status=!known?"нет флагов":ok?"флаги совместимы с CA24":"нет полного набора флагов";
  string zone=q.c2<0||q.bd<0||q.b7<0?"нет данных":(q.b7&32)!=0?"B7.5":(q.bd&1)!=0?"блок BD.0":
   (q.c2&248)!=0?"блок "+String.Join(", ",Enumerable.Range(3,5).Where(i=>(q.c2&(1<<i))!=0).Select(i=>"C2."+i)):
   (q.c2&7)==0?"зона неизвестна":"зона "+(q.c2&7)+" • запись не подтверждена";
  return "УДК по кадру — "+status+"    /    410E–4118 — "+zone;
 }
 void ChooseLog()''')
replace('Logs.cs','+"\\nAFR возрастом','+"\\n"+OxygenState(q)+"\\nAFR возрастом')
replace('Logs.cs','  var r=ReadLog(new StringReader(s));','''  var probe=new Sample{b7=64,c1=39,c2=17,c5=0,bd=0};
  Require(OxygenState(probe).Contains("C2.4")&&OxygenState(probe).Contains("CA24"),"gates");
  Require(OxygenState(new Sample()).Contains("нет данных"),"missing flags");
  var r=ReadLog(new StringReader(s));''')
