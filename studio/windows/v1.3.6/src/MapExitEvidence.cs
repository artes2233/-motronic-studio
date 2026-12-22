using System;
using System.Globalization;
namespace MotronicNative {
internal enum WorkerStopOrigin {None,WallDeadline,UserCancellation,ErrorLogCap,ErrorLogFraming,Other,Dispose}
internal enum WorkerHandleState {Unknown,Running,Exited}
internal enum MapFailureStage {Setup,Loop,Send,Read,StdoutEof,ValidateFrame,Budget,SendOff,ReadOff,StdoutEofOff,ValidateOff,JoinOff}
internal sealed class WorkerExitSnapshot {
 internal uint Pid,NativeStatus,PollResult;
 internal WorkerHandleState State;
 internal bool HasExitCode,StopSucceeded,StopSawRunning,ShutdownTimedOut,IsolationConfirmed;
 internal WorkerStopOrigin Origin;
}
internal static class MapExitEvidence {
 static string D(long value){return value.ToString(CultureInfo.InvariantCulture);}
 internal static string Classify(MapFailureStage stage,WorkerExitSnapshot p,bool rejectedData){
  if(p.HasExitCode && p.State!=WorkerHandleState.Exited) return "PROCESS_EVIDENCE_INVALID";
  if(p.HasExitCode && p.NativeStatus==126 && p.StopSucceeded && p.StopSawRunning){
   switch(p.Origin){
    case WorkerStopOrigin.WallDeadline:return "HOST_WALL_STOP_RECORDED";
    case WorkerStopOrigin.UserCancellation:return "HOST_CANCELLATION_STOP_RECORDED";
    case WorkerStopOrigin.ErrorLogCap:return "HOST_STDERR_CAP_STOP_RECORDED";
    case WorkerStopOrigin.ErrorLogFraming:return "HOST_STDERR_FRAMING_STOP_RECORDED";
   }
  }
  if(stage==MapFailureStage.JoinOff && p.ShutdownTimedOut)return "SHUTDOWN_JOIN_TIMEOUT";
  if(rejectedData){
   if(stage==MapFailureStage.ValidateFrame)return "FRAME_REJECTED";
   if(stage==MapFailureStage.ValidateOff)return "SHUTDOWN_ACK_REJECTED";
   if(stage==MapFailureStage.Read || stage==MapFailureStage.ReadOff)return "STDOUT_FRAMING_REJECTED";
  }
  if(p.State==WorkerHandleState.Exited && p.HasExitCode){
   // Report only the pinned monitor's public return categories, not a specific fault.
   // Exit zero without the OFF handshake is still an aborted session.
   if(p.IsolationConfirmed && p.Origin==WorkerStopOrigin.None && p.NativeStatus==3)return "MONITOR_EXIT3_GUARD_GROUP";
   if(p.IsolationConfirmed && p.Origin==WorkerStopOrigin.None && p.NativeStatus==6)return "MONITOR_EXIT6_STEP_GUARD";
   return "PROCESS_EXIT_OBSERVED";
  }
  if(p.State==WorkerHandleState.Exited)return "PROCESS_EXIT_CODE_UNAVAILABLE";
  if(stage==MapFailureStage.StdoutEof || stage==MapFailureStage.StdoutEofOff)return "STDOUT_EOF_CAUSE_UNKNOWN";
  if(stage==MapFailureStage.Budget)return "BUDGET_RENEWAL_FAILED_CAUSE_UNKNOWN";
  return "FAILURE_CAUSE_UNKNOWN";
 }
 internal static string[] Fields(MapFailureStage stage,WorkerExitSnapshot p,bool rejectedData,long pendingSlot,long lastTick,long sinceRenewalMs){
  return new[]{"ABORT","BOUNDARY_V1",Classify(stage,p,rejectedData),stage.ToString(),D(p.Pid),p.State.ToString(),
   p.HasExitCode?D(p.NativeStatus):"-",D(p.PollResult),p.Origin.ToString(),p.StopSucceeded?"1":"0",
   p.StopSawRunning?"1":"0",p.ShutdownTimedOut?"1":"0",D(pendingSlot),D(lastTick),D(sinceRenewalMs)};
 }
}
}
