using System;
using System.Windows.Forms;
static class CompareApp {
 [STAThread] static void Main(){
  Application.EnableVisualStyles();
  try{using(var f=new Form{Text="Motronic Studio  /  A/B",Width=1250,Height=830,StartPosition=FormStartPosition.CenterScreen}){
   f.Controls.Add(new MotronicAB.DiagnosticABView{Dock=DockStyle.Fill});Application.Run(f);
  }}catch(Exception ex){MessageBox.Show(ex.Message,"Архив A/B недоступен");}
 }
}
