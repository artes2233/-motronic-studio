using System;
using System.Drawing;
using System.Windows.Forms;
using MotronicNative;
class CompareApp {
 [STAThread] static void Main(){
  Application.EnableVisualStyles();
  Application.SetCompatibleTextRenderingDefault(false);
  using(var f=new Form{Text="Motronic Studio   /   Сводка различий BIN",ClientSize=new Size(1180,720),MinimumSize=new Size(920,510),StartPosition=FormStartPosition.CenterScreen}){
   f.Controls.Add(new RomCompareView());Application.Run(f);
  }
 }
}
