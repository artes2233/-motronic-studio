from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED
from argparse import ArgumentParser
import csv,io,json

HERE=Path(__file__).resolve().parent
ROM="f0ddb26d396827a4e8e8911abcc824057a2149f74b69284499ce6bb1d63f88fb"
MASK="5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8"
GUARD="32fe6322fa9334ad9fe117cab1f721e75191071da6f940bd2184fd3ff50b0db3"
PILOT="752cd5a2e4314f11b39ada37ba592a3c"
LONG="564eefbeb1d649ac9f04f94155db983c"
B25="eeebfc13af494731a899fc54e0c40873"
STOCK_PIN="18ebb3c9231e4fafac09034f7a82c4caf2835892937f8be4a9a31e55614fe358"
CH=("STATUS_MOTORDREHZAHL","STATUS_MOTORTEMPERATUR")
def h(b):return sha256(b).hexdigest()
def j(o):return (json.dumps(o,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode()
def read(p):return json.loads(p.read_bytes())

def parsed(raw):
 events=defaultdict(list)
 for index,line in enumerate(raw.decode("ascii").splitlines(),1):
  tag,payload=line.split(",",1);events[tag].append((index,payload))
 return events
def ints(rows):
 return [tuple(map(int,b.split(","))) for _,b in rows]

def check_native(path,count,identifier,records,tag):
 r=read(path/"Fresh_Profile_Receipt.json");o=r["observed"];a=read(path/"Native_Sealed_Attestation.json")
 g=read(path/"Fixed_Profile_Registration.json");f=g["entered_read_only_case_sha256"];plan=g["plan"]
 b=read(path/"build_receipt.json")
 assert r["result"]=="PASS" and r["native_exit"]==0 and r["observations"]==count and r["run_id"]==a["run_id"]==o["run_id"]==identifier
 assert r["registered_case"]==a["case"]==o["registered_case"]==g["registered_case"]=="ZERO_CAL_14400"
 assert r["profile"]==o["profile"]==g["profile"]==plan["mode"] and r["rom_sha256"]==a["rom_sha256"]==f["rom.bin"]==ROM and r["mask_sha256"]==a["mask_sha256"]==f["mask.bin"]==MASK
 assert a["input_tape_sha256"]==f["model_input.csv"]==b["fixture_sha256"] and b["same_qualified_guard_sha256"]==f["guard_offline.py"]==GUARD
 assert a["native_worker_sha256"]==r["native_worker_sha256"]==f["worker"]==b["worker_sha256"]
 assert a["caps_all_zero"] and a["readonly_case_and_usr"] and a["no_new_privs"] and a["seccomp_mode"]==2
 assert not a["workspace_visible"] and not a["external_client_bytes"] and a["exposed_device_nodes"]==[] and a["fds"]==[0,1,2]
 assert a["native_exec"]=="same_process_already_guarded" and all(a["namespaces_separate"].values()) and set(a["network_creation_blocked"].values())=={"EPERM"}
 assert plan["reads"]==count and plan["period"]==5200000 and plan["first_timeout"]==19000000 and plan["inter_timeout"]==600000 and plan["profile_max"]==127
 assert not g["existing_profile_admission_changed"] and g["same_guard_environment_and_resource_limits"]
 assert all(h((path/"case"/n).read_bytes())==p for n,p in f.items())
 native=(path/"native_primary.log").read_bytes();mixed=(path/"capture/stdout.log").read_bytes()
 assert h(native)==r["raw_trace_sha256"] and h(mixed)==r["native_stdout_sha256"]
 assert native==b"\n".join(x[8:] for x in mixed.splitlines() if x.startswith(b"PRIMARY,"))+b"\n"
 term=[json.loads(x.split(b",",1)[1]) for x in mixed.splitlines() if x.startswith(b"APP_QUALITY,")]
 assert len(term)==1 and term[0]["state"]=="NO_FRESH" and term[0]["run_id"]==identifier
 assert o["fresh_data_after_close"] is False
 m=parsed(native);wires=ints(m["WIRE"]);stores=ints(m["SBUF_STORE"])
 assert len(wires)==len(stores)==o["source_counters"]["native_wire"]
 assert all((i,t,n)==(ix,w,v)[:1]+(t,v) and 3200<=t-w<=3712 and bpc==0x23e8 and bdt==320
     for (i,t,n),(ix,w,bpc,v,bdt) in zip(wires,stores,strict=True))
 wire_ledger=bytes(x[2] for x in wires)
 idraw=bytes.fromhex("0d01f63530343030323136323003")
 assert wire_ledger[3:17]==idraw and wire_ledger.count(idraw)==1 and wires[16][1]==o["full_id_model_tick"]
 q=ints(m["QUIET_READY_SLOT"]);op=ints(m["READ_OPPORTUNITY"])
 nout=ints(m["VIRTUAL_RX_SCHEDULE"]);nin=ints(m["VIRTUAL_RX_DELIVERED"]);stop=ints(m["VIRTUAL_RX_STOP"])
 assert len(q)==len(op)==count
 for i,(sl,readrow) in enumerate(zip(op,o["reads"],strict=True)):
  index,due,actual=sl;idxA,idxB=readrow["wire_indices"]
  fw=wires[idxA:idxB+1];packet=bytes(x[2] for x in fw)
  assert (index,due,actual)==(readrow["index"],readrow["slot_due_model_tick"],readrow["slot_native_tick"])
  assert index==i and due==o["full_id_model_tick"]+5200000*(i+1) and 0<=actual-due<=512
  assert readrow["sequence"]==2+2*i<255 and readrow["epoch"]==1 and readrow["phase"]=="FRESH" and readrow["job"]==CH[i%2]
  assert packet.hex()==readrow["native_frame_hex"] and len(packet)==6 and packet[1]==readrow["sequence"]+1
  assert (packet[3] if not i%2 else int.from_bytes(packet[3:5],"big"))==readrow["raw"]
  assert fw[-1][1]==readrow["rx_end_tick"] and actual<fw[0][1]<=fw[-1][1]
 assert len(nout)==len(nin)==len(stop)==o["source_counters"]["queued"]
 assert all(i==j0==k and v==w and e==0 and f0==0 and s0==1 and 3040<=u-t<=3552 and 3360<=w0-t<=3872
            for (i,t,v),(j0,u,w,e),(k,w0,f0,s0) in zip(nout,nin,stop,strict=True))
 tactual=[p[1] for p in nout]
 for _,lo,hi in q:assert not any(lo<t1<hi for t1 in tactual)
 assert len(m["END"])==1 and m["END"][0][1].startswith("NATIVE_CLOSED,")
 terminal=tuple(map(int,m["END"][0][1].split(",")[1:]));assert terminal[0]==o["close_model_tick"] and terminal[-7:]==(0,0,0,0,0,0,1)
 assert ints(m["NATIVE_CLOSE_PC"])[-1]==(o["close_model_tick"],0x26b0)
 span=o["close_model_tick"]-o["full_id_model_tick"]
 assert span==o["ID_to_CLOSE_model_ticks"]
 for n in ("Fixed_Profile_Registration.json","Fresh_Profile_Receipt.json","Native_Sealed_Attestation.json","build_receipt.json",
           "sealed_fixture.json","native_primary.log","capture/stdout.log"):
  records[tag+"/"+n]=(path/n).read_bytes()
 bcsv=io.StringIO(newline="")
 fields=("index","job","phase","epoch","sequence","slot_due_model_tick","slot_native_tick","rx_end_tick","raw","display","unit","native_frame_hex")
 wcsv=csv.DictWriter(bcsv,fieldnames=fields,extrasaction="ignore",lineterminator="\n")
 wcsv.writeheader();wcsv.writerows(o["reads"]);records[tag+"/Native_Reads.csv"]=bcsv.getvalue().encode()
 return {"run_id": identifier,"id_ascii":o["id_ascii"],"id_tick":o["full_id_model_tick"],"close_tick":o["close_model_tick"],
         "duration_ticks":span,"duration_model_s":span/8000000,"named_reads":count,"matched_wire":len(wires),
         "matched_virtual_deliveries":len(stop),"quiet_model_slots_verified":len(q),"after_close":"NO_FRESH",
         "source_counters":o["source_counters"],"native_primary_sha256":h(native)},o,r

def zwrite(path,data):
 data["SHA256SUMS.txt"]="".join(f"{h(v)}  {k}\n" for k,v in sorted(data.items())).encode()
 with ZipFile(path,"x") as z:
  for n,x in sorted(data.items()):
   info=ZipInfo(n,(2026,12,19,0,0,0));info.create_system=3;info.external_attr=0o100644<<16
   z.writestr(info,x,compress_type=ZIP_DEFLATED,compresslevel=9)
 with ZipFile(path) as z:assert z.testzip() is None and len(z.namelist())==len(data) and all(z.read(n)==x for n,x in data.items())
 return {"path":str(path),"size":path.stat().st_size,"sha256":h(path.read_bytes()),"members":len(data)}

def main():
 p=ArgumentParser();p.add_argument("stock_control",type=Path);a=p.parse_args();archives={}
 pilot,_,_=check_native(HERE/"zero14400-cadence-probe",4,PILOT,archives,"pilot")
 result,reads,r=check_native(HERE/"zero14400-long-once",96,LONG,archives,"long")
 assert r["prior_cadence_probe"]==PILOT and result["duration_ticks"]==500610386
 assert h(a.stock_control.read_bytes())==STOCK_PIN
 with ZipFile(a.stock_control) as z:
  assert z.testzip() is None;sb=json.loads(z.read("long/Fresh_Profile_Receipt.json"));so=sb["observed"]
 assert sb["run_id"]==B25 and so["full_id_model_tick"]==99084478 and sb["mask_sha256"]==MASK
 assert so["actually_applied_model_inputs"]==reads["actually_applied_model_inputs"]
 events=[];pairs=list(zip(so["reads"],reads["reads"],strict=True))
 assert len(pairs)==96
 for x,y in pairs:
  assert x["index"]==y["index"] and x["job"]==y["job"]
  events.append({"index":x["index"],"job":x["job"],"B25_model_tick":x["rx_end_tick"],"ZERO14400_model_tick":y["rx_end_tick"],
   "B25_RAW":x["raw"],"ZERO14400_RAW":y["raw"],"ZERO14400_minus_B25_tick":y["rx_end_tick"]-x["rx_end_tick"],
   "same_tick":x["rx_end_tick"]==y["rx_end_tick"],"same_raw":x["raw"]==y["raw"]})
 sio=io.StringIO(newline="");w=csv.DictWriter(sio,fieldnames=list(events[0]),lineterminator="\n");w.writeheader();w.writerows(events)
 archives["B25_vs_ZERO14400_Read_Opportunities.csv"]=sio.getvalue().encode()
 record={"method":"Native past-source joins; no new run. Compare same ordinal named opportunity, not same tick.",
     "source_identity":{"prior_B25_run":B25,"prior_B25_archive_sha256":STOCK_PIN,"common_mask":MASK,"ZERO14400_ROM":ROM},
     "fresh_pilot":pilot,"fresh_long_ZEROCAL14400":result,"same_applied_plant_windows":len(reads["actually_applied_model_inputs"]),
     "same_wake_groups":so["actually_applied_wake"]==reads["actually_applied_wake"],
     "same_slot_pairs":len(events),"same_tick_pairs":sum(k["same_tick"] for k in events),"same_raw_pairs":sum(k["same_raw"] for k in events),
     "native_frame_byte_equal_pairs":sum(x["native_frame_hex"]==y["native_frame_hex"] for x,y in pairs),
     "first_changed_RPM":next(x for x in reads["reads"] if x["job"]==CH[0] and x["raw"]==22),
     "first_changed_ECT":next(x for x in reads["reads"] if x["job"]==CH[1] and x["raw"]==212),
     "excluded":"Studio UI for this ZERO, 2400-long, hardware, real baud, FAST, write, external map read, edit effect and restore",
     "repeat_guest_tests":0}
 archives["Primary_Cross_Check.json"]=j(record)
 archives["README_RU.md"]=('''# Длительное штатное чтение · exact ZERO CAL 14400

Один новый виртуальный run 564eefbeb1d649ac9f04f94155db983c, отдельная регистрация. ID 5040021620 на 99 041 760 → штатный CLOSE на 599 652 146; 500 610 386 тактов = 62,57629825 с модели. 8 МГц относится к модели, не времени компьютера или реальному устройству. Пилот 752cd5a2e4314f11b39ada37ba592a3c отдельный и не включён в длительность.

48 RPM и 48 ОЖ, измеренные как нативные ответы VM. RAW20/22 → 800/880 об/мин, RAW240/212 → 82/88 °C по прикладной шкале DME31. 1076 полных нативных байтов и 1074 локальных доставок, ноль reset/watchdog/ошибок. После CLOSE контроллер не выдаёт прежние значения. Использовались только штатные идентификация, чтение RPM/ОЖ и штатное завершение. Никакого доступа к реальному ECU, записи, FAST или произвольных запросов. Физическая скорость не измерялась.

Сравнение со старым отдельным B25 сделано по одноимённому порядковому окну/каналу на одинаковых применённых входах; исходные раздельные такты сохраняются. Это не подмена тактов, ROM, сессии или physical measurements. ZERO 2400 в длительном режиме не запускался. Эта проверка ZERO запущена из отдельного изолированного раннера, не из Studio и не в браузере. Только данные: без BIN, маски, исполнительных файлов и исходников.
''').encode()
 out=HERE/"deliverable_checked";out.mkdir()
 ez=zwrite(out/"Motronic_405_ZERO_CAL_14400_DME31_60S_Actual_Evidence_v1.zip",archives)
 src={k:(HERE/k).read_bytes() for k in ("run_registered_long_zero14400.py","readable_zero14400_controller.py","native_long_worker_tail.cpp","verify_and_pack_zero14400.py")}
 for label in ("zero14400-cadence-probe","zero14400-long-once"):
  for n in ("Fixed_Profile_Registration.json","build_receipt.json"):
   src[label+"/"+n]=(HERE/label/n).read_bytes()
 src["README_RU.md"]=('''# Отдельный изолированный ZERO CAL 14400: preflight → pilot → long

Это только исходники одного exact виртуального read-only сценария; существующие Studio/B25/короткие профили и их допуски не заменены. Используйте ту же квалифицированную Linux x86-64 среду с G++14.2.0 и прежним exact bwrap/seccomp wrapper. Профиль принимает только ZERO CAL 14400 32768 Б SHA f0ddb26d396827a4e8e8911abcc824057a2149f74b69284499ce6bb1d63f88fb. B25 и ZERO 2400 он отвергает.

Для флагов смотрите справку run_registered_long_zero14400.py: обязательны exact входы ZERO 14400, прежний Workbench Engine Mode Matrix ZIP из проекта, exact поздний исходный штатный профиль (SHA 982f58ec9521581c1c0721b0af1cc8267af83a7a3a10832aebf193a6fc699f18), отдельная short primary ZIP для данного ZERO (8960e0c7a8aae05d986f0afa41b15463ab02ec6da9c5fe279dc689d362f13b87) и отдельная контрольная B25 long primary ZIP (18ebb3c9231e4fafac09034f7a82c4caf2835892937f8be4a9a31e55614fe358). Эти архивы не служат ответами свежего запуска. Preflight не запускает гостя, затем один самостоятельный pilot, а long требует квитанцию именно успешного pilot этого SHA и те же условия изоляции. Никакого fallback на B25/short, повторов, произвольного транспорта, writes или FAST.

Фактически данный exact standalone long выдал 96 штатных чтений и 62,57629825 с модели ID → CLOSE без reset/watchdog. Studio и графический браузер у данного ZERO не проверялись. Не входит ROM, маска, ELF, драйвер, установщик или транспорт к реальному блоку.
''').encode()
 sz=zwrite(out/"Motronic_405_ZERO_CAL_14400_DME31_60S_Sealed_Profile_Source_v1.zip",src)
 print(j({"data":ez,"source":sz,"proof":record}).decode(),end="")
if __name__=="__main__":main()
