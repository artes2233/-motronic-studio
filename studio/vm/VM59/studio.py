from pathlib import Path as P
s=P('Simulator58.cs').read_text(encoding='utf-8-sig').replace('VM58','VM59')
s=s.replace('if(mode>=4)interval=3000;','if(mode>=4)interval=mode==6?1500:3000; int delay=mode==6?48000:0;')
s=s.replace('*interval)+";HSI','*interval+delay)+";HSI').replace('Пауза 10 оборотов • 3000 тактов"','Пауза 10 оборотов • 3000 тактов","HSI после 48000 тактов • 1500 тактов","Пропуск 44 позиций • 3000 тактов","Пропуск 45 позиций • 3000 тактов"')
s=s.replace('if((mode==4','if((mode==7&&i>=2010&&i<2054)||(mode==8&&i>=2010&&i<2055)||(mode==4')
s=s.replace('   open.IsEnabled=true;',r'''   var diag=File.ReadLines(Path.Combine(result,"diagnostics.csv")).Skip(1).Select(x=>x.Split(';')).ToArray();
   var lost=diag.FirstOrDefault(x=>x[0]=="lost");
   if(lost!=null)msg.Text+="\nПервая потеря HSI    такт "+lost[1]+"    PC "+lost[2]+"    FIFO "+lost[3];
   var before=diag.FirstOrDefault(x=>x[0]=="ff");
   if(before!=null&&reset!=null&&reset.StartsWith("RST "+before[2]+" "))msg.Text+="\nПеред сбросом    Timer2 "+before[9]+"    R1C "+before[10]+"    458A "+before[14];
   open.IsEnabled=true;''')
s=s.replace('  Require(b[0x4c50]', '''  var delayed=Simulate(Directory.GetCurrentDirectory(),400,1500,null,null,6);
  Require(File.ReadLines(Path.Combine(delayed,"diagnostics.csv")).All(x=>!x.StartsWith("lost;")),"VM59 delayed HSI");
  Require(File.ReadLines(Path.Combine(delayed,"..","inputs.csv")).Contains("49500;HSI;1;1"),"VM59 delayed edge");
  Require(b[0x4c50]''')
P('Simulator59.cs').write_text(s,encoding='utf-8-sig')
s=P('build42.py').read_text(encoding='utf-8-sig').replace('VM58','VM59').replace('VM405_58','VM405_59').replace('Simulator58','Simulator59').replace('Studio42.exe','Studio43.exe').replace('Studio 4.2','Studio 4.3').replace('test42.txt','test43.txt')
P('build43.py').write_text(s,encoding='utf-8-sig')
