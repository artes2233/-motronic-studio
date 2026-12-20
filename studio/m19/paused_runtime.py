"""Optional local lab sidecar. One pinned same-process VM; fixed capabilities."""
import os,secrets,select,stat,subprocess,tempfile,time
from pathlib import Path
import fresh_bridge as F
import paused_contract as C
import paused_proof as P

need=C.need
COMMAND_DEADLINE=8.0
IDLE_DEADLINE=35.0
ACTIVE_DEADLINE=95.0
SEALED_DEADLINE=120.0

class Active:
    def __init__(self,manager,req):
        self.manager=manager;self.req=req;self.tmp=tempfile.TemporaryDirectory(prefix="paused-adc-",dir=manager.root)
        self.root=Path(self.tmp.name);self.out=self.root/"observed";self.out.mkdir(mode=0o700)
        self.ids={"job_id":"liveadcjob-"+secrets.token_hex(16),"run_id":"liveadcrun-"+secrets.token_hex(16),
                  "launcher_nonce":secrets.token_hex(24)}
        self.revision_nonce=secrets.token_hex(16);self.hist=[];self.pairs=[];self.pending=None;self.sealed=None
        self.child=None;self.pidfd=None;self.err=None;self.state=None;self.started=self.last=time.monotonic_ns()
        try:
            manager.check_pins()
            self.fixed,self.base=C.initial()
            input_file=self.root/"initial_tape.csv";F.write(input_file,self.base);input_file.chmod(0o400)
            self.err=(self.root/"worker.stderr").open("xb")
            paths=(manager.worker,manager.rom,manager.mask,input_file,self.out)
            self.child=subprocess.Popen([*(str(p.resolve()) for p in paths),str(C.HORIZON)],cwd=self.root,
                            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.err,bufsize=0,close_fds=True,
                            env={"LC_ALL":"C","LANG":"C"},preexec_fn=F.lim,start_new_session=True)
            self.pidfd=os.pidfd_open(self.child.pid)
            line=self.read()
            self.proc=self.process_identity()
            need(self.proc["parent_pid"]==os.getpid(),"PAUSE_PROCESS_WRONG_PARENT")
            self.state=C.decode_frame(line,self.child.pid)
            need(self.state["status"]=="READY" and self.state["cycle"]==self.state["steps"]==self.state["revision"]==0 and
                 self.state["pending"]==self.state["applied_pairs"]==0 and
                 self.state["native_seq"]==9 and (self.state["raw0"],self.state["raw2"])==(C.BASE[0],C.BASE[2]),
                 "PAUSE_BAD_READY_HANDSHAKE")
            self.meta={"schema":C.SESSION,"profile":C.PROFILE,**self.ids,"request_nonce":req["request_nonce"],
                       "rom_sha256":F.ROM_SHA,"mask_sha256":F.MASK_SHA,"worker_sha256":C.WORKER,"worker_source_sha256":C.SOURCE,
                       "initial_tape_sha256":C.BASE_TAPE,"process":self.proc}
            self.append("start",req,None,line)
        except BaseException:
            self.close();raise

    def read(self):
        end=time.monotonic()+COMMAND_DEADLINE;buf=b""
        while not buf.endswith(b"\n"):
            remaining=end-time.monotonic()
            need(remaining>0 and len(buf)<2047 and select.select([self.child.stdout],[],[],remaining)[0],
                 "PAUSE_WORKER_RESPONSE_TIMEOUT_OR_CAP")
            bit=os.read(self.child.stdout.fileno(),2047-len(buf))
            need(bit,"PAUSE_WORKER_CLOSED_PIPE")
            buf+=bit
            need(b'\n' not in buf[:-1],"PAUSE_UNSOLICITED_RESPONSE")
        need(time.monotonic()<=end,"PAUSE_LATE_WORKER_RESPONSE")
        return buf.decode("ascii")

    def process_identity(self):
        p=self.child
        need(p.poll() is None and self.pidfd is not None and not select.select([self.pidfd],[],[],0)[0],"PAUSE_CHILD_NOT_ALIVE")
        dir=Path("/proc")/str(p.pid)
        row=F.block(dir/"stat",4096).decode("ascii")
        state=row.rsplit(")",1)[1].split()
        need(state[0]!="Z" and row.split(" ",1)[0]==str(p.pid),"PAUSE_PROC_STAT_IDENTITY")
        node=(dir/"exe").stat();original=self.manager.worker.stat()
        need((node.st_dev,node.st_ino)==(original.st_dev,original.st_ino),"PAUSE_PROCESS_NOT_PINNED_FILE")
        x={"pid":p.pid,"parent_pid":int(state[1]),"kernel_start_ticks":int(state[19]),
           "exe_sha256":F.sha(F.block(dir/"exe",F.FILE_MAX,C.WORKER))}
        C.proc_check(x)
        return x

    def append(self,op,req,cmd,line):
        now=time.monotonic_ns()
        self.hist.append({"op":op,"request":req,"private_input_frame":cmd,"private_output_frame":line,
                          "next_pause_nonce":self.revision_nonce,"elapsed_ns":now-self.started,"process":self.proc})
        self.last=now

    def auth(self,req):
        C.check_keys(req,(*C.IDS,*C.TEMP_AUTH),"PAUSE_CURRENT_AUTH_FIELDS")
        C.identity_fields(req,self.ids)
        need(type(req["revision"]) is int and req["revision"]==self.state["revision"] and
             C.hex32(req["pause_nonce"],"PAUSE_REVISION_NONCE")==self.revision_nonce,"PAUSE_STALE_REVISION")

    def command(self,op,req,msg):
        need(self.process_identity()==self.proc,"PAUSE_OS_PROCESS_CHANGED_BEFORE_FRAME")
        n=self.child.stdin.write(msg.encode("ascii"))
        need(n==len(msg),"PAUSE_WORKER_COMMAND_WRITE")
        line=self.read()
        current=C.decode_frame(line,self.child.pid)
        C.next_state(op,self.state,current,self.pending,req)
        if op!="seal":
            need(self.process_identity()==self.proc,"PAUSE_OS_PROCESS_CHANGED_AFTER_FRAME")
        if op=="stage":
            self.pending={k:req[k] for k in C.STAGE_FIELDS}
            self.pairs.append(self.pending)
        if op=="advance" and not current["pending"]:
            self.pending=None
        self.state=current;self.revision_nonce=secrets.token_hex(16)
        self.append(op,req,msg,line)
        if op=="seal":self.seal()

    def seal(self):
        need(self.child.wait(timeout=2)==0 and os.read(self.child.stdout.fileno(),1)==b"","PAUSE_WORKER_EXIT_NOT_SEALED")
        self.err.close()
        self.manager.check_pins()
        need(self.base==F.block(self.root/"initial_tape.csv",65536,C.BASE_TAPE) and
             {p.name for p in self.out.iterdir()}==set(F.NATIVE_NAMES+C.WORKER_EXTRA) and
             all(stat.S_ISREG(p.lstat().st_mode) for p in self.out.iterdir()),"PAUSE_SEAL_SOURCE_FILES")
        files={k:F.block(self.root/k,F.FILE_MAX) for k in C.OBSERVED}
        files.update({"initial_tape.csv":self.base,"fixed_profile.json":self.fixed,"effective_tape.csv":C.effective_tape(self.base,self.pairs),
                      "session.json":F.canonical(self.meta),"command_history.json":F.canonical(self.hist),
                      "worker.stderr":F.block(self.root/"worker.stderr",8192)})
        m=P.reconstruct(files,self.manager.rom,self.manager.mask);b=F.canonical(m)
        dst=self.root/"capture.zip";F.zip_out(dst,files,b)
        export=F.block(dst,F.EXPORT_MAX)
        self.sealed={"receipt":P.receipt(m,b,export),"manifest_canonical":b.decode(),"manifest":m}
        self.last=time.monotonic_ns()

    def report(self):
        return {"schema":C.SESSION,**self.ids,"mode":C.MODE,"profile":C.PROFILE,"request_nonce":self.req["request_nonce"],
                "pause_nonce":self.revision_nonce,"initial_tape_sha256":C.BASE_TAPE,"process":self.proc,"state":self.state,
                **(self.sealed or {})}

    def close(self):
        if self.child is not None:
            if self.child.poll() is None:
                self.child.terminate()
                try:self.child.wait(timeout=.5)
                except subprocess.TimeoutExpired:
                    self.child.kill();self.child.wait(timeout=1)
            self.child.stdin.close();self.child.stdout.close()
        if self.err is not None and not self.err.closed:self.err.close()
        if self.pidfd is not None:os.close(self.pidfd);self.pidfd=None
        self.tmp.cleanup()

class Lab:
    def __init__(self,parent,worker,rom,mask):
        self.root=parent/"paused_lab";self.root.mkdir(mode=0o700)
        self.worker=self.root/"stock-paused-observer";self.rom=self.root/"stock-b25-rom";self.mask=self.root/"stock-b25-mask"
        for to,from_,cap,pin,mode in ((self.worker,worker,F.FILE_MAX,C.WORKER,0o500),
             (self.rom,rom,32768,F.ROM_SHA,0o400),(self.mask,mask,8192,F.MASK_SHA,0o400)):
            F.write(to,F.block(Path(from_),cap,pin,cap if to!=self.worker else None));to.chmod(mode)
        self.active=None;self.nonces=set()

    def check_pins(self):
        for p,cap,h in ((self.worker,F.FILE_MAX,C.WORKER),(self.rom,32768,F.ROM_SHA),(self.mask,8192,F.MASK_SHA)):
            F.block(p,cap,h)

    def close(self):
        old,self.active=self.active,None
        if old is not None:old.close()

    def expire(self):
        a=self.active
        if a:
            now=time.monotonic_ns()
            if a.sealed:
                if now-a.last>=int(SEALED_DEADLINE*1e9):self.close()
            elif a.child.poll() is not None or now-a.last>=int(IDLE_DEADLINE*1e9) or now-a.started>=int(ACTIVE_DEADLINE*1e9):
                self.close()

    def request(self,op,req,retire=None):
        self.expire()
        if op=="start":
            C.start_check(req)
            need(self.active is None,"PAUSE_RELEASE_EXISTING_SESSION_FIRST")
            n=req["request_nonce"]
            need(n not in self.nonces and len(self.nonces)<64,"PAUSE_DUPLICATE_NONCE_OR_SESSION_CAP")
            self.check_pins()
            if retire:retire()
            self.nonces.add(n)
            self.active=Active(self,req)
            return self.active.report()
        a=self.active
        need(a is not None,"PAUSE_NO_ACTIVE_SESSION")
        if op in ("release","export"):
            a.auth(req)
            if op=="release":
                result={"status":"released",**a.ids};self.close();return result
            need(a.sealed is not None,"PAUSE_EXPORT_REQUIRES_SEAL")
            return F.block(a.root/"capture.zip",F.EXPORT_MAX,a.sealed["receipt"]["export_sha256"])
        need(op in ("status","advance","stage","seal") and a.sealed is None,"PAUSE_ACTION_NOT_ACTIVE")
        frame=C.request_frame(op,req,a.ids,a.state,a.revision_nonce,len(a.pairs))
        try:a.command(op,req,frame)
        except BaseException:
            self.close();raise
        return a.report()

