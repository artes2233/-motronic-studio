"""Build Studio 4.3 directly from the tested offline and bench sources."""
import os,subprocess,tempfile,shutil
from pathlib import Path
D=Path(__file__).resolve().parent
E=D.parent/'ENG7951'
os.chdir(D)
W=Path(os.environ['windir'])/'Microsoft.NET/Framework64/v4.0.30319'
def read(p):return Path(p).read_text('utf-8-sig')
def put(p,s):
 f=T/p;f.write_text(s,'utf-8-sig');return f
def section(s,start,end,new):
 a=s.index(start);b=s.index(end,a);return s[:a]+new+s[b:]
def variant(s,i):
 lines=[];active=[True]
 for row in s.splitlines():
  tag=row.strip()
  if tag.startswith('#if '):active.append({'UDK':i>=2,'FAST14400':i%2==1}[tag[4:]])
  elif tag=='#else':active[-1]=not active[-1]
  elif tag=='#endif':active.pop()
  elif all(active):lines.append(row)
 assert len(active)==1
 return '\n'.join(lines).replace('namespace K7951 {','namespace Bench%d {'%i)
host="""
 public static byte[] Host(byte[] image,IWin32Window parent,bool linked,bool test){
  Protocol.source=(byte[])image.Clone();
  try{
   Protocol.Load(image);
   using(var f=new Studio()){
    f.Text="Motronic Studio 4.3    /    "+f.Text+(linked?"    •    Проект":"    •    Отдельная база");
    if(test){f.ShowInTaskbar=false;f.Opacity=0;f.Show();f.TestAdc();Application.DoEvents();f.TestSelection();f.Close();return Protocol.Image(f.current);}
    f.linkedProject=linked;
    f.ShowDialog(parent);
    return f.takeBack?Protocol.Image(f.current):null;
   }
  }finally{Protocol.source=null;}
 }
 bool linkedProject,takeBack;
"""
with tempfile.TemporaryDirectory() as tmp:
 T=Path(tmp)
 shutil.copy2(D.parent/'VM59/VM405_59.exe',T/'VM405.exe')
 src=['Simulator59.cs','Known.cs',put('Unified.cs',read('Unified.cs').replace('VM55','VM59')),'Logs.cs']
 s=section(read('Studio.cs'),' void Tools(){',' byte[] Transfer','')
 s=s.replace('File.ReadAllBytes("Catalog3.json")','Resource("Catalog3.json")').replace('File.ReadAllText("Catalog3.json")','ContentOf("Catalog3.json")')
 s=s.replace('Directory.GetFiles("Banks","*.dat")','typeof(Studio).Assembly.GetManifestResourceNames().Where(x=>x.EndsWith(".dat")&&x!="mask.dat")').replace('var b=File.ReadAllBytes(path);Require(Known.Banks','var b=Resource(path);Require(Known.Banks')
 s=s.replace('File.OpenRead("Studio31.xaml")','new MemoryStream(Resource("Studio4.xaml"))')
 s=s.replace('TestParameters();TestLogs();','TestParameters();TestLogs();TestUnified();').replace('adaptation switch OK','adaptation switch + 4 integrated profiles + VM59 ADC test OK')
 s=s.replace('bool test=args.Contains("--test");try{','bool test=args.Contains("--test");try{System.Windows.Forms.Application.EnableVisualStyles();')
 src.append(put('Studio.cs',s))
 src.append(put('Parameters.cs',read('Parameters.cs').replace('File.ReadAllBytes("scalar_reads.csv")','Resource("scalar_reads.csv")').replace('File.ReadLines("scalar_reads.csv")','ContentOf("scalar_reads.csv").Split(new[]{(char)13,(char)10},StringSplitOptions.RemoveEmptyEntries)')))
 x=put('Studio4.xaml',read('Studio31.xaml').replace('Studio 3.1','Studio 4.3').replace('Стенд и логи','Стенд и отчёты'))
 src.append(put('Report.cs',read(E/'UDK/Report.cs').replace('static string Run(','public static string Run(')))
 sr=read(E/'SRAM405_Read.cs').split(' static int Main')[0].replace('Console.WriteLine','log.WriteLine')
 sr=sr.replace(' static int Check',' readonly StringWriter log=new StringWriter(); public static string Decode(byte[] b){var r=new Reader();int status=r.Check(b);return r.log.ToString()+(status==3?"Недостаточно согласованных данных":"");} int Check')
 src.append(put('Reader.cs',sr+'}}'))
 profiles=['Стенд 2400','FAST 14400','УДК 2400','УДК 14400']
 for i,name in enumerate(profiles):
  k=variant(read(E/'K7951.cs'),i)
  k=k[:k.index('static class Entry {')]+'}'
  k=section(k,' public static byte[] Base(){',' public static int[][] Tables',' public static byte[] source; public static byte[] Base(){return (byte[])source.Clone();}\n')
  original=read(E/'K7951.cs')
  demo=original[original.index('   var req=Protocol.Request(2,9,1,0,43477);'):original.index('   int[] clean=Curve.Smooth')]
  demo=demo.replace('args.Contains("--pipe-test")','false').replace('"test"','"demo"+typeof(Studio).Namespace')
  demo+='if(count!=3)throw new Exception("session");'
  k=k.replace(' public Studio(){',host.replace('f.Close();return Protocol.Image','f.Close();'+demo+'return Protocol.Image')+' public Studio(){')
  k=k.replace('  Btn(this,"Папка логов"', '  speed.DropDownStyle=ComboBoxStyle.DropDownList;speed.Items.Clear();speed.Items.Add("'+('14400' if i%2 else '2400')+'");speed.SelectedIndex=0;\n  Btn(this,"Папка логов"')
  k=k.replace('   if(dirty&&MessageBox.Show("Закрыть', '''   if(linkedProject&&!uncertain&&!Protocol.Image(current).SequenceEqual(Protocol.Base())){
    var choice=MessageBox.Show(this,"Передать три таблицы на проверку в проект? Нет — закрыть без переноса. Отмена — остаться на стенде.","Motronic Studio 4.3",MessageBoxButtons.YesNoCancel,MessageBoxIcon.Question,MessageBoxDefaultButton.Button3);
    if(choice==DialogResult.Cancel){e.Cancel=true;closing=false;return;}
    takeBack=choice==DialogResult.Yes;return;
   }
   if(dirty&&MessageBox.Show("Закрыть''')
  src.extend([put('Stand%d.cs'%i,k),put('Curve%d.cs'%i,variant(read(E/'Curve.cs'),i))])
 resources=[x,T/'VM405.exe',E/'inputs/mask.dat',Path('Catalog3.json'),Path('scalar_reads.csv'),*Path('Banks').glob('*.dat')]
 exe=T/'MotronicStudio43.exe'
 subprocess.run([W/'csc.exe','/nologo','/codepage:65001','/target:winexe','/main:Studio','/out:'+str(exe),*['/r:'+n+'.dll' for n in ['System.Web.Extensions','System.Xaml','System.Windows.Forms','System.Drawing']],*['/r:'+str(W/'WPF'/(n+'.dll')) for n in ['PresentationFramework','PresentationCore','WindowsBase']],*['/resource:'+str(p)+','+p.name for p in resources],*src],check=True)
 with tempfile.TemporaryDirectory(dir=D) as isolated:
  root=Path(isolated);app=root/exe.name;shutil.copy2(exe,app)
  result=subprocess.run([app,'--test'],cwd=root,timeout=20)
  if (root/'failure.txt').exists():print(read(root/'failure.txt'))
  result.check_returncode()
  print(read(root/'test.txt'))
  shutil.copy2(root/'test.txt','test43.txt')
 shutil.copy2(exe,exe.name)


