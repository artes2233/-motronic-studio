using System;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Windows.Forms;

namespace MotronicNative {
internal sealed partial class Studio {
 readonly MapReadOverlay mapReads=new MapReadOverlay();
 MapBodyIndex mapReadIndex;
 F425Archive f425Archive;
 Stock trackerStock;
 bool trackerStockMatch;
 string trackerIndexError,f425ArchiveError;
 long archiveLookup;
 MapTrackSource trackerSelection=MapTrackSource.LiveVirtual;
 StandSnapshot lastTrackerSnapshot;
 MapTrackStatus trackStatus;

 void OpenMapTracking(){
  try {mapReadIndex=MapBodyIndex.Open(root);}
  catch(IOException e){trackerIndexError=e.Message;}
  catch(InvalidDataException e){trackerIndexError=e.Message;}
  if(mapReadIndex!=null)try {f425Archive=F425Archive.Open(root,mapReadIndex);}
  catch(IOException e){f425ArchiveError=e.Message;}
  catch(InvalidDataException e){f425ArchiveError=e.Message;}
 }
 ToolStripMenuItem BuildMapTraceMenu(){
  return Group("Трекер",
   MI("Свежий виртуальный 405",SelectLiveMapTracker),
   MI("F425 · архив · D2=30",()=>SelectArchiveMapTracker(5514472L)),
   MI("F425 · архив · D2=38",()=>SelectArchiveMapTracker(7122494L)),
   MI("Показать факты чтения…",ShowMapReadEvidence));
 }
 void SelectArchiveMapTracker(long tick){
  SourceChangeAllowed();
  Data.Need(f425Archive!=null&&f425Archive.Exact(tick)!=null,"Нет точного архивного вызова F425. "+f425ArchiveError);
  Data.Need(Stock!=null&&Stock.Hash==Data.B25,"Для архива нужен точный штатный B25/7951; другой профиль не подменяется");
  if(unified.Bound){LeaveSession();RunUi();}
  trackerSelection=MapTrackSource.ArchiveVirtual;archiveLookup=tick;mapReads.Clear();
  SetMode("grid");SelectMap("F425");UpdateTrack();
 }
 void SelectLiveMapTracker(){
  trackerSelection=MapTrackSource.LiveVirtual;archiveLookup=0;mapReads.Clear();UpdateTrack();
 }
 void ClearLiveTracker(){
  if(trackerSelection!=MapTrackSource.LiveVirtual)return;
  mapReads.Clear();lastTrackerSnapshot=null;
  if(grid!=null)grid.Invalidate();
 }
 MapTrackRoute ActiveMapRoute(){
  if(View!="grid"||IsDraft()||Stock==null||Stock.Hash!=Data.B25||SelectedMap==null||mapReadIndex==null)return null;
  return MapTrackRoute.Find(trackerSelection,Data.Hex(SelectedMap.Address));
 }
 MapTraceKey ActiveMapKey(StandSnapshot s){
  var route=ActiveMapRoute();if(route==null)return null;
  if(trackerSelection==MapTrackSource.ArchiveVirtual)return f425Archive!=null?MapTraceKey.ForRoute(route,f425Archive.RunId,0):null;
  return s!=null&&s.Valid&&!s.Stopped&&!s.Failed&&s.Epoch>0?MapTraceKey.ForRoute(route,s.Id,s.Epoch):null;
 }
 void MapTrackerSelectionChanged(){
  // Called before grid cells are replaced. Never let the previous equal-size map
  // paint into a different selection while the 55ms timer is still pending.
  if(trackerStock!=Stock){trackerStock=Stock;trackerStockMatch=mapReadIndex!=null&&mapReadIndex.VerifyB25(Stock);mapReads.Clear();}
  mapReads.InvalidateIfDifferent(ActiveMapKey(lastTrackerSnapshot));
 }
 void PaintMapTracking(Graphics g){
  if(!trackerStockMatch)return;
  var s=lastTrackerSnapshot;var key=ActiveMapKey(s);
  if(key==null)return;
  mapReads.PaintGrid(grid,g,key,s==null?0:s.HostNs);
 }
 void UpdateTrack(){
  UpdateTrackSnapshot(ReadIntegrated(),StandRunning);
 }
 void UpdateTrackSnapshot(StandSnapshot source,bool live){
  SessionTick(source,live);
  var s=unified.Fresh?source:null;
  lastTrackerSnapshot=s;
  if(layoutWithStand!=null&&layoutWithStand.RowStyles.Count>=5&&layoutWithStand.RowStyles[2].Height!=32)layoutWithStand.RowStyles[2].Height=32;
  if(compactPedal!=null)compactPedal.Enabled=live;
  int before=mapReads.FrameCount;
  MapTrackerSelectionChanged();
  var src=trackerSelection==MapTrackSource.ArchiveVirtual?"АРХИВ M13":"ВИРТУАЛЬНЫЙ 405";
  var text=src+": ";var route=ActiveMapRoute();MapBody body=SelectedMap==null||mapReadIndex==null?null:mapReadIndex.Get(SelectedMap);
  trackStatus=MapTrackStatus.NoMap;bool refresh=false;
  if(mapReadIndex==null){trackStatus=MapTrackStatus.InvalidSource;text+="нет точного индекса";}
  else if(Stock!=null&&Stock.Hash!=Data.B25){trackStatus=MapTrackStatus.WrongProfile;text+="не тот ROM";}
  else if(View!="grid"||IsDraft()||SelectedMap==null)text+="для таблицы стока";
  else if(!trackerStockMatch||body==null||!body.Binds(SelectedMap)){trackStatus=MapTrackStatus.InvalidSource;text+="геометрия не подтверждена";}
  else if(route==null){trackStatus=MapTrackStatus.NoConfirmedRoute;text+="чтение не подтверждено";}
  else {
   var old=mapReads.Current;
   trackStatus=trackerSelection==MapTrackSource.ArchiveVirtual?
    mapReads.ApplyArchive(Stock,SelectedMap,body,route,f425Archive,archiveLookup):
    mapReads.ApplyLive(s,Stock,SelectedMap,body,route);
   var f=mapReads.Current;
   if(f==null)text+=trackStatus==MapTrackStatus.InvalidSource?"нет точного архива":trackerSelection==MapTrackSource.ArchiveVirtual?"нет точного архивного вызова":s!=null&&s.Failed?"разрыв / UNKNOWN":"нет свежего чтения";
   else {
    int unique=f.Cells.Select(c=>c.Native.Address).Distinct().Count();
    text+=body.MapAddress+" • "+unique+" яч. • "+(trackerSelection==MapTrackSource.ArchiveVirtual?f.Native.First:f.Native.Last);
   }
   refresh=trackerSelection==MapTrackSource.LiveVirtual&&mapReads.FrameCount>0||
    old!=null&&f==null||old==null&&f!=null||old!=null&&f!=null&&old.Native!=f.Native;
  }
  if(trackStatus!=MapTrackStatus.LiveRead&&trackStatus!=MapTrackStatus.ArchiveRead&&trackStatus!=MapTrackStatus.NoNewRead)mapReads.Clear();
  if(smallStand!=null&&smallStand.Text!=text)smallStand.Text=text;
  PaintSession(source,live);
  if(refresh||before>0&&mapReads.FrameCount==0)grid.Invalidate();
 }
 void ShowMapReadEvidence(){
  UpdateTrack();var s=lastTrackerSnapshot;var key=ActiveMapKey(s);
  var f=mapReads.Visible(key,s==null?0:s.HostNs);
  if(f==null){
   MessageBox.Show(this,(smallStand!=null?smallStand.Text:"Трекер недоступен")+
    (String.IsNullOrEmpty(trackerIndexError)?"":"\n"+trackerIndexError)+
    "\nГеометрия и вызов карты сами по себе не доказывают чтение её ячеек.", "Факты чтения");
   return;
  }
  string source=key.Source==MapTrackSource.ArchiveVirtual?
   "Сохранённый виртуальный прогон M13. Не текущая телеметрия.":"Свежий виртуальный 405. Не физический ЭБУ.";
  string detail=String.Join("\n",f.Cells.Select(c=>String.Format(Data.Invariant,"0x{0:X4} · RAW {1} · PC {2:X4} · такт {3} · {4:P1}{5}",
   c.Native.Address,c.Native.Raw,c.Native.PC,c.Native.Tick,c.Native.Weight,c.Native.ZeroOuter?" · нулевой вклад":"")));
  MessageBox.Show(this,source+"\n"+f.Geometry.MapAddress+" · вызов "+f.Native.First+" · CD "+f.Native.CD+" / D2 "+f.Native.D2+
   " RAW · R48 "+f.Native.Q+" RAW Q8.8\nСеанс "+key.Run+(key.Epoch==0?" • без диагностической эпохи":" • эпоха "+key.Epoch)+
   "\n\n"+detail+"\n\nПовтор адреса означает отдельное чтение. Проценты — геометрический вес, не физическая величина.",
   "Факты чтения карты");
 }
}
}
