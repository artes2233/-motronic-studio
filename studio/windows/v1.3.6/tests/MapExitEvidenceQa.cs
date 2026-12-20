using System;
namespace MotronicNative {
internal static class MapExitEvidenceQa {
 static int passed;
 static WorkerExitSnapshot Exit(uint n){return new WorkerExitSnapshot{State=WorkerHandleState.Exited,NativeStatus=n,HasExitCode=true,IsolationConfirmed=true};}
 static void Need(bool ok,string text){if(!ok)throw new Exception(text);passed++;Console.WriteLine("PASS "+text);}
 static void Eq(string expected,WorkerExitSnapshot p,MapFailureStage s=MapFailureStage.StdoutEof,bool invalid=false){
  string got=MapExitEvidence.Classify(s,p,invalid);
  Need(expected==got,expected+" ["+s+", "+p.State+", "+p.Origin+"]");
 }
 public static int Main(){
  Eq("STDOUT_EOF_CAUSE_UNKNOWN",new WorkerExitSnapshot{State=WorkerHandleState.Running});
  Eq("STDOUT_EOF_CAUSE_UNKNOWN",new WorkerExitSnapshot());
  Eq("PROCESS_EXIT_OBSERVED",Exit(0));
  Eq("PROCESS_EXIT_CODE_UNAVAILABLE",new WorkerExitSnapshot{State=WorkerHandleState.Exited});
  Eq("PROCESS_EXIT_OBSERVED",Exit(126));
  Eq("PROCESS_EXIT_OBSERVED",Exit(259));
  Eq("MONITOR_EXIT3_GUARD_GROUP",Exit(3));
  Eq("MONITOR_EXIT6_STEP_GUARD",Exit(6));
  var notPinned=Exit(3);notPinned.IsolationConfirmed=false;Eq("PROCESS_EXIT_OBSERVED",notPinned);
  var wall=Exit(126);wall.Origin=WorkerStopOrigin.WallDeadline;wall.StopSawRunning=true;
  Eq("PROCESS_EXIT_OBSERVED",wall);
  wall.StopSucceeded=true;Eq("HOST_WALL_STOP_RECORDED",wall);
  wall.StopSawRunning=false;Eq("PROCESS_EXIT_OBSERVED",wall);
  wall.StopSawRunning=true;wall.NativeStatus=3;Eq("PROCESS_EXIT_OBSERVED",wall);
  wall.NativeStatus=126;wall.Origin=WorkerStopOrigin.UserCancellation;Eq("HOST_CANCELLATION_STOP_RECORDED",wall);
  wall.Origin=WorkerStopOrigin.ErrorLogCap;Eq("HOST_STDERR_CAP_STOP_RECORDED",wall);
  wall.Origin=WorkerStopOrigin.ErrorLogFraming;Eq("HOST_STDERR_FRAMING_STOP_RECORDED",wall);
  wall.Origin=WorkerStopOrigin.Dispose;Eq("PROCESS_EXIT_OBSERVED",wall);
  var timeout=new WorkerExitSnapshot{State=WorkerHandleState.Running,ShutdownTimedOut=true};
  Eq("SHUTDOWN_JOIN_TIMEOUT",timeout,MapFailureStage.JoinOff);
  Eq("STDOUT_EOF_CAUSE_UNKNOWN",timeout);
  Eq("FRAME_REJECTED",timeout,MapFailureStage.ValidateFrame,true);
  Eq("STDOUT_FRAMING_REJECTED",timeout,MapFailureStage.Read,true);
  Eq("SHUTDOWN_ACK_REJECTED",timeout,MapFailureStage.ValidateOff,true);
  Eq("BUDGET_RENEWAL_FAILED_CAUSE_UNKNOWN",timeout,MapFailureStage.Budget);
  var inconsistent=Exit(3);inconsistent.State=WorkerHandleState.Running;Eq("PROCESS_EVIDENCE_INVALID",inconsistent);
  var fields=MapExitEvidence.Fields(MapFailureStage.StdoutEof,new WorkerExitSnapshot{PollResult=258},false,2106,673920010,4224);
  Need(fields.Length==15&&fields[0]=="ABORT"&&fields[1]=="BOUNDARY_V1"&&fields[6]=="-"&&fields[12]=="2106"&&fields[13]=="673920010"&&fields[14]=="4224","structured record; no raw exception/message");
  Console.WriteLine("TOTAL="+passed+" SUBPROCESS_EXECUTIONS=0 FIRMWARE_EXECUTIONS=0");return 0;
 }
}
}
