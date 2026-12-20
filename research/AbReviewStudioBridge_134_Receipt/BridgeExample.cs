using System;
using System.Windows.Forms;
namespace MotronicNative {
 internal static class BridgeExample {
  // In M50StandWindow, call BridgeExample.Compare(this, review, RefreshReview).
  internal static void Compare(IWin32Window window,StreamReview journal,Action refresh){
   try{
    var profile=R3Inputs.Open(AppDomain.CurrentDomain.BaseDirectory,"demo",false);
    AbReviewStudioBridge.Open(window,journal,profile);
   }catch(Exception e){MessageBox.Show(window,e.Message,"Сравнение архивов");}
   finally{refresh();}
  }
 }
}
