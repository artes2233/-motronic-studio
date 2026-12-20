import csv,io,zipfile,hashlib,collections,bisect,json,sys,pathlib
src=pathlib.Path(sys.argv[1]); out=pathlib.Path(sys.argv[2]);out.mkdir(exist_ok=True)
assert hashlib.sha256(src.read_bytes()).hexdigest()=="ac24cc45b1978ba0ffee7049751955e4a87291c671c1b22727fdf01292e74e19"
with zipfile.ZipFile(src) as z:
 def rows(n):return list(csv.DictReader(io.StringIO(z.read(n).decode()),delimiter=";"))
 paths=["warm_idle_1754/base","warm_phase_1758/result","warm_phase_1800/result"]
 lockrows=[r for r in rows(paths[2]+"/cam_phase_native.csv") if r["actual_pc"]=="e1cd" and not int(r["before_a8"])&64 and int(r["after_a8"])&64]
 assert len(lockrows)==1
 lock=int(lockrows[0]["cycle"]); assert lock==2430584
 frames=[];results={}; details=[]
 for idx,path in enumerate(paths):
  ex=rows(path+"/exchange.csv"); bus=rows(path+"/bus_outputs.csv")
  cmd=[r for r in bus if r["address"]=="6040" and r["pc"]=="e3fc"]
  duplicate=[r for r in bus if r["address"]=="6040" and r["pc"]=="e401"]
  assert len(cmd)==len(duplicate)==207
  assert all(int(a["cycle"])<int(b["cycle"]) and a["byte"]==b["byte"] for a,b in zip(cmd,duplicate))
  assert len(ex)==208 and ex[0]["length"]=="9"
  assert all(int(a["byte"])==int(b["command_hex"],16) and int(a["cycle"])<int(b["ack_cycle"]) and int(b["word_le_raw"])==int.from_bytes(bytes.fromhex(b["data_hex"])[-2:],"little")==int(b["ram44d8"]) for a,b in zip(cmd,ex[1:]))
  times=[int(r["cycle"]) for r in cmd]; masks=[r for r in bus if r["pc"]=="ddeb" and r["address"]=="6041" and int(r["byte"])!=255]
  count=collections.Counter(); first_single=None
  for r in masks:
   t=int(r["cycle"]); k=bisect.bisect_right(times,t)-1; assert 0<=k<len(cmd)-1
   slot=int(cmd[k]["byte"])&7; assert slot<6
   single=idx==2 and t>=lock
   expected=255 ^ (1<<slot) if single else 255 ^ ((1<<(slot%3)) | (1<<(slot%3+3)))
   actual=int(r["byte"]); assert actual==expected
   assert int(cmd[k+1]["byte"])&7==(slot+1)%6
   if single and first_single is None:first_single=t
   count["single" if single else "paired"]+=1
   details.append([path,t,times[k],times[k+1],slot,f"{actual:02X}",f"{expected:02X}","single" if single else "paired"])
  frames.append((ex,cmd));results[path]={"frame_rows":len(ex),"command_writes":len(cmd),"paired_masks":count["paired"],"single_masks":count["single"],"first_single":first_single}
 base,neg,pos=frames;assert base==neg
 assert all(a["word_le_raw"]==b["word_le_raw"] for a,b in zip(base[0],pos[0]))
 diffs=[(int(b["cycle"]),int(a["byte"]),int(b["byte"])) for a,b in zip(base[1],pos[1]) if a["byte"]!=b["byte"]]
 assert len(diffs)==206 and all((a^b)&~7==0 for _,a,b in diffs)
 first_single=results[paths[2]]["first_single"]
 summary={"source_sha256":hashlib.sha256(src.read_bytes()).hexdigest(),"scope":"VERIFIED_ARCHIVED_TRACE; original B25 matched offline scenarios; no new VM; no physical mapping or D9 causality","runs":results,"mask_total":len(details),"lock_pc":"E1CD","lock_cycle":lock,"first_changed_command":diffs[0],"pre_lock_changed_commands":sum(t<lock for t,a,b in diffs),"post_lock_changed_commands":sum(t>=lock for t,a,b in diffs),"first_single_delay_model_ticks":first_single-lock,"paired_formula":"FF XOR ((1<<(slot%3)) | (1<<(slot%3+3)))","single_formula":"FF XOR (1<<slot)","word_match_count":len(base[0])-1}
 with (out/"mask_witness.csv").open("w",newline="") as f:
  w=csv.writer(f);w.writerow(["case","mask_cycle","prior_command_cycle","next_command_cycle","slot","actual_hex","expected_hex","mode"]);w.writerows(details)
 (out/"report.json").write_text(json.dumps(summary,indent=2)+"\n")
 print(json.dumps(summary,indent=2))
