#!/usr/bin/env python3
"""Read-only verification of one completed Studio/HTTP/native run; packaging only."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED,ZipInfo
import json
import runpy

HERE=Path(__file__).resolve().parent
BASE="f1644d9acfe2116d1602d32bb872068d4401bb40a98920570b97735c4a2b87d2"
HTML="a69476eb099ea2e6bb9ddfcd7f64057cb3aefec4de8693d0c72f8a4a59f14325"
RED="5aa2817b50e84093accbb790274658a8"
RED_ARCHIVE="3dbee524e2cd616ba38b8f3a283881450359292659fe20dd256a9722491646a1"
def h(b):return sha256(b).hexdigest()
def j(x):return (json.dumps(x,sort_keys=True,ensure_ascii=False,indent=2)+"\n").encode()
def lines(path):return [json.loads(x) for x in path.read_bytes().splitlines()]

def putzip(o,data):
 data["SHA256SUMS.txt"]="".join(f"{h(v)}  {k}\n" for k,v in sorted(data.items())).encode()
 with ZipFile(o,"x") as z:
  for k,v in sorted(data.items()):
   i=ZipInfo(k,(2026,12,19,0,0,0));i.create_system=3;i.external_attr=0o100644<<16
   z.writestr(i,v,compress_type=ZIP_DEFLATED,compresslevel=9)
 with ZipFile(o) as z:assert z.testzip() is None and len(z.namelist())==len(data) and all(z.read(k)==v for k,v in data.items())
 return {"path":str(o),"sha256":h(o.read_bytes()),"bytes":o.stat().st_size,"members":len(data)}

def main():
 cli=ArgumentParser(description=__doc__)
 cli.add_argument("--app-base",type=Path,required=True)
 cli.add_argument("--report",type=Path,required=True)
 cli.add_argument("--evidence",type=Path,required=True)
 cli.add_argument("--output",type=Path,required=True)
 arg=cli.parse_args()
 old=arg.app_base.read_bytes();new=(HERE/"START_RU.html").read_bytes()
 app_add=(HERE/"long_panel.html").read_bytes()+b"<script>\n"+(HERE/"long_panel.js").read_bytes()+b"</script>\n"
 assert h(old)==BASE and h(new)==HTML and new.count(app_add)==1 and new.replace(app_add,b"",1)==old
 q=json.loads(arg.report.read_bytes())
 inv=q["native_receipt"]["invocation_id"];run=q["native_receipt"]["run_id"]
 station,evidence=arg.evidence/"invocations",arg.evidence/"invocations"/inv
 native=evidence/"new-native";raw=(native/"capture/stdout.log").read_bytes()
 assert len(list(station.iterdir()))==1 and run not in (RED,"eeebfc13af494731a899fc54e0c40873","ff044c29aae84bf2bed726ec0eff1185")
 assert q["page_sha256"]==HTML and q["guest_requests_on_load"]==0 and [r["status"] for r in q["appCalls"]]==[200]
 assert [x["status"] for x in q["negative"]]==[403,400,409]
 assert q["final"]["endpoint_state"]=="NO_FRESH" and q["final"]["rpm"]==q["final"]["ect"]==["UNKNOWN","—","—"]
 check=lines(Path(str(arg.report)+".checkpoints.jsonl"))
 assert [x["event"] for x in check]==["CLICK"]+["VISIBLE_ACTIVE_VALUE"]*4+["FINAL_DOM"]
 assert check[-1]["view"]==q["final"] and [dict((k,v) for k,v in x.items() if k!="event") for x in check[1:-1]]==q["snapshots"]
 events=lines(evidence/"Host_Stream_Events.jsonl")
 snapped=[x for x in events if x.get("state")=="OBSERVED"];e=[x for x in events if x["event"]=="ACTUAL_NATIVE_END_OBSERVED"]
 assert len(e)==1 and e[0]["run_id"]==run and len(snapped)==96
 assert all(x["host_time_ns"]<e[0]["host_time_ns"] and x["run_id"]==run and x["flushed"] is True for x in snapped)
 assert [x["index"] for x in snapped]==list(range(96))
 reads=[x for x in q["messages"] if x["state"]=="OBSERVED"]
 assert len(reads)==q["observations_delivered_during_VM"]==96
 assert [x["state"] for x in q["messages"][:3]]==["STARTING","BOUND","IDENTIFIED"] and [x["state"] for x in q["messages"][-2:]]==["NATIVE_STOP","COMPLETE"]
 m=runpy.run_path(str(HERE/"RUN_STUDIO_B25_LONG.py")); cap=m["Capture"](); router=m["RunnerOutput"]()
 for row in (evidence/"profile_host_stdout.jsonl").read_bytes().splitlines():router.add(row)
 assert router.registered["run_id"]==run and router.terminal["run_id"]==run
 for row in raw.splitlines():cap.add(row)
 verified=m["Station"].finish(None,native,0,run,0,router.terminal,cap)
 assert all(q["native_receipt"][k]==v for k,v in verified.items())
 receipt=json.loads((evidence/"Final_App_Receipt.json").read_bytes())
 assert receipt["run_id"]==run and receipt["live_records_delivered"]==96 and receipt["fresh_data"] is False
 assert receipt["archive_used_as_runtime"] is False
 rec=raw.splitlines()
 for src,ev,host in zip(cap.rows,reads,snapped,strict=True):
  assert host["index"]==ev["index"] and host["tick_model"]==ev["tick_model"] and ev["run_id"]==run
  assert host["primary_source_line_1"]==ev["primary_source_line_1"]
  row=rec[ev["primary_source_line_1"]-1]
  assert row.startswith(b"LIVE_NAMED_RX,") and json.loads(row.split(b",",1)[1])==src
  assert src["rx_end_tick"]==ev["tick_model"] and src["raw"]==ev["raw"] and src["display"]==ev["value"]
 proofs=[]
 for snap in q["snapshots"]:
  prefix=raw[:snap["primary_prefix_bytes"]]
  assert h(prefix)==snap["primary_prefix_sha256"] and b"\nPRIMARY,END," not in prefix
  assert (snap["client_host_abs_ms"]*1000000<e[0]["host_time_ns"] and run in snap["view"]["source"] and
          snap["native_END_not_in_observed_prefix"])
  at=snap["primary_capture_line_1"]
  frame=prefix.splitlines()[at-1]
  channel=0 if snap["channel"]=="RPM" else 1
  a=json.loads(frame.split(b",",1)[1])
  assert frame.startswith(b"LIVE_NAMED_RX,") and a["job"]==m["CHA"][channel]
  assert a["raw"]==snap["raw"] and a["rx_end_tick"]==snap["tick_model"]
  assert (snap["view"]["rpm"] if not channel else snap["view"]["ect"])[1:]==[str(a["raw"]),str(a["rx_end_tick"])]
  proofs.append({"channel":snap["channel"],"raw":a["raw"],"display":a["display"],"unit":a["unit"],
    "tick_model":a["rx_end_tick"],"capture_line_1":at,
    "pre_END_primary_prefix_bytes":len(prefix),"pre_END_primary_prefix_sha256":h(prefix)})
 assert {tuple(x[k] for k in ("channel","raw")) for x in proofs}=={("RPM",20),("RPM",22),("ECT",240),("ECT",212)}
 assert q["gui"]=="NOT_RUN_NODE_DOM_REAL_HTTP"
 seal=verified["attestation_sha256"]
 proof={"qualification":"NEW_ACTUAL_STUDIO_HTTP_GUARDED_VM","status":"PASS","only_exact_stock_B25":True,
  "invocation_id":inv,"run_id":run,"app_entry_sha256":HTML,"old_page_sha256":BASE,
  "launch_adapter_sha256":h((HERE/"RUN_STUDIO_B25_LONG.py").read_bytes()),
  "old_page_inverse_exact":True,"no_auto_launch":True,"positive_app_posts":1,"held_out_transport_metadata":[403,400,409],
  "primary_HTTP_joined":96,"visible_current_UI_before_real_native_end":proofs,"controller_and_UI_NO_FRESH_after_native_CLOSE":True,
  "readouts":verified,"case_isolation_sha256":seal,"GUI":"NOT_RUN; exact full UI mounted in Node DOM with real loopback and new guest",
  "ZERO_long":"NOT_RUN; no separately qualified long ZERO profile",
  "no_real_ecu_FAST_write_or_changes_to_stable_short_firmware":True,"old_red_evidence_sha256":RED_ARCHIVE}
 arg.output.mkdir()
 docs={k:(HERE/k).read_bytes() for k in ("START_RU.html","long_panel.html","long_panel.js","assemble_long.py",
 "RUN_STUDIO_B25_LONG.py","QA_STUDIO_B25_LONG.py","test_studio_long.cjs","pinned_dom_support.js","verify_pack_studio_b25_long.py")}
 docs["Exact_Studio_Qualification.json"]=j(proof)
 docs["README_RU.md"]=('''# Motronic Studio · отдельный длительный read-only сеанс B25

Это отдельные исходники и проверенный HTML, не замена Studio/RC2/короткого сценария. Кнопка запускает ровно один новый stock B25 сесcионный ВМ-профиль. Никаких реальных устройств, FAST, записи и долгого ZERO CAL. Показания активны только до END, при закрытии RPM/ОЖ и RAW очищаются. ID и итог закрытого сеанса остаются отдельно.

## Локальный проверенный вход

В Linux-среде с уже принятыми изоляцией и профилем распаковать два поставляемых отдельно ZIP длительного B25 (Actual Evidence и Sealed Profile Sources): из первого нужна папка cadence/, из второго три исходных файла профиля рядом. Используется прежний exact ZERO CAL Late Standard Read Source ZIP только как источник шкалы, штатного wake и обвязки, не для запуска ZERO; это обязательный проверенный ввод. В рабочем каталоге должны быть stock25/b25/7951.bin exact B25 и Motronic_405_Workbench_Engine_Mode_Matrix_v1.zip. Никаких BIN, масок, ELF, драйверов или установщика в этой копии.

Запустите из данной папки, указав собственные пути с этими разрешёнными точными входами:
python3 -I -B RUN_STUDIO_B25_LONG.py --profile-sources PATH_TO_LONG_B25_SOURCES --cadence-evidence PATH_TO_CADENCE --project PATH_TO_APPROVED_PROJECT --sealed-reference PATH_TO_EXACT_LATE_SOURCE_ZIP --evidence NEW_PRIVATE_DIRECTORY

Откройте полученный адрес 127.0.0.1, найдите «Длительная диагностика · B25 · виртуальный ЭБУ» и нажмите его кнопку. Пустой файл из каталога/архив вместо нового гостя использовать нельзя. При отказе одного из обязательных источников, штатного B25 или изоляции нет запасного режима и нет повтора. Чтобы повторить с отдельным запуском, нужен новый каталог. Профиль ZERO сюда не подходит.

Подтверждены 96 нативных чтений (48 RPM, 48 температуры ОЖ), 62,5770765 с модели от полного ID до CLOSE. Проверен именно основной HTML через реальный localhost HTTP в Node DOM; обычный графический браузер, экранная разметка, физический ЭБУ и Windows не проверялись. Данные приёмки идут отдельно, не являются любым доступным источником реального времени.
''').encode()
 data={}
 for n in ("Fixed_Profile_Registration.json","Fresh_Profile_Receipt.json","Native_Sealed_Attestation.json","native_primary.log",
           "capture/stdout.log","build_receipt.json","sealed_fixture.json"):
  data["native/"+n]=(native/n).read_bytes()
 for n in ("Final_App_Receipt.json","Host_Stream_Events.jsonl","profile_host_stdout.jsonl"):
  data["application/"+n]=(evidence/n).read_bytes()
 data["QA_Studio_DOM_HTTP_Actual.json"]=arg.report.read_bytes()
 data["QA_Active_Display_Checkpoints.jsonl"]=Path(str(arg.report)+".checkpoints.jsonl").read_bytes()
 data["Exact_Studio_Qualification.json"]=j(proof)
 data["README_RU.md"]=('''# Длинная штатная виртуальная диагностика B25 прямо из Studio

Новая сессия '''+run+''', не standalone и не повтор архивных значений. ID 5040021620 → штатный CLOSE, интервал 500 616 612 тактов или 62,5770765 секунды при 8 МГц модели, без времени до ID или после штатного закрытия. 96 нативных ответов: 48 RPM (800/880), 48 ОЖ (82/88 °C по штатной шкале в VM). Все 96 пришли от одного нового гостя в реальный HTTP; четыре отображённых значения доказаны снимками ещё растущей первичной трассы без END. В таблице текущих значений после CLOSE ровно UNKNOWN, RAW и такты очищены. Ноль reset/watchdog. Подтверждено в Node DOM через обычный вход HTML и реальный локальный HTTP; графический браузер/реальное оборудование не запускались.

Доказательство предтерминального UI: SHA каждого сохранённого префикса проверяется по байтам native/capture/stdout.log. Для каждого видимого значения есть точная строка LIVE_NAMED_RX, её WIRE/SBUF и отдельный реальный такт. Финишная квитанция приложения связывает собственные запрос, run ID, ROM, маску, исходное наблюдение и аттестацию. Базовая нативная трасса детерминирована; самостоятельный старый запуск и первый RED имеют другие UUID и отдельные исходные файлы.

Без BIN, масок, исполняемых файлов, прошивок, физического вызова, FAST и записи. Долгий ZERO CAL не запускался: ему нужен собственный квалифицированный профиль.
''').encode()
 out={"source":putzip(arg.output/"Motronic_405_Studio_B25_Long_Virtual_ReadOnly_Source_v1.zip",docs),
      "evidence":putzip(arg.output/"Motronic_405_Studio_B25_Long_Virtual_ReadOnly_Actual_Evidence_v1.zip",data),
      "summary":proof}
 print(j(out).decode(),end="")
if __name__=="__main__":main()
