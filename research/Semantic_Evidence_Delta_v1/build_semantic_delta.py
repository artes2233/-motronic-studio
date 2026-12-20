"""Create a compact verified semantic overlay from exact existing project artifacts."""
import argparse
import io
import json
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

import semantic_loader as V

SOURCE = {
    "v28": ("Motronic_405_Document_Audit_v28.zip",
            "ab195f2dcbf7b1d0f010f148418a0cf30dd415943ef8db8d2ef56bda95e66683",
            "docs_ledger/v28/SHA256_INPUTS.txt"),
    "v29": ("Motronic_405_Document_Audit_v29.zip",
            "6605a4c7f4e73a053d6a1090c1a1265e6e2c4d15530843ed4aaa991c105740e9",
            "docs_ledger/v29/SHA256_INPUTS.txt"),
    "v40": ("Motronic_405_Document_Audit_v40.zip",
            "7bd7a4c9ff9cdaaa9f9630e5ff2bbb24e92479139f57698fb17923a3c2849334",
            "docs_ledger/v40/SHA256_INPUTS.txt"),
    "v47": ("Motronic_405_Document_Audit_v47.zip",
            "8939e077775dcae0dc573c36811ea4e16ba6980be14ce81ca6c05aeee2b77d0e",
            "SHA256_INPUTS.txt"),
    "dot54": ("Motronic_405_DOT54_All99_Map_Descriptors.zip",
              "94d8a6be2d467e1532baa1dd4b8e2bebef7a722b7ef442869b5279c8c1fc3899",
              "coord54/SHA256_INPUTS.txt"),
    "idle": ("agent_idle/Motronic_405_Idle_Upstream_F838_44F0.zip",
             "1749bbf8e15dfa9af2c860979c1cd5a8d21674230c00383dcd84c5164c3e980d",
             "inputs.sha256"),
    "ign": ("agent_ignition_modes/Motronic_405_Native_Ignition_Modes_CAM.zip",
            "b3838331456071a80d2e1c496c17cc955d4e6b6b9883d61f3848451e5cd367ea",
            "INPUTS.sha256"),
    "load": ("Motronic_405_Load_to_F0FC_v1.zip",
             "6283db270e4d1bc3f7d6a470d23e8cfca16489ab9f8783248e656fbf8deaa63f",
             None),
}
DOT49 = ("Motronic_405_DOT49_Native_MAF_Fallback.zip",
         "562c23131ea6e72b30d449ad5f70b9ac1956be9b29dee52c31da5fa7a4c9138b")
RAW_LABEL = {
    "EEFC":"Преобразование байтов 463C и 463D в цифровые D0 и D4",
    "EF24":"Порог переключения состояния по RAW CD",
    "EF60":"Расчёт RAW слова 44D2 (статически)",
    "F0BB":"Табличный множитель 9A55 при B6.1=1",
    "F0DA":"Табличный множитель 9A55 при B6.1=0 и B6.0=1",
    "F0FC":"Табличный множитель 9A55 на осях CD×D2",
    "F20A":"Код 4663 из CD×CB при R27.0=0",
    "F321":"Вклад D4 в цифровой аккумулятор R20 через 8258",
    "F337":"Вклад D4 в цифровой аккумулятор R20 через 825A",
    "F351":"Дополнительный вклад D4 в цифровой аккумулятор R20 через 8256",
    "F38F":"Вклад CD в цифровой аккумулятор R20 через 824E",
    "F3AB":"Вклад CD×D2 в цифровой аккумулятор R20 при B6.0=1 (путь A2C2)",
    "F425":"Вклад CD×D2 в цифровой аккумулятор R20 при B6.0=0 (путь A2C2)",
    "F838":"Выход 46D0 из CD×D2 в наблюдаемом виде 8×8",
    "F8B8":"Код 4622 из RAW D4",
    "F8C4":"Код Q8.8 в R54 из RAW C9",
}
ROM_FILES = {"b20":"stock25/b20/7951.bin","b25":"stock25/b25/7951.bin","cfaf":"temp_audit/7951.bin"}
MASK_FILE = "temp_audit/mask.bin"
CATALOG_FILE = "motronic_structural99_r1/catalog.json"
CONTEXT = {
    "passport_rev43": ("mvp03_root_review_0259/rev43/Motronic_Project_State.md",
        "d00f3efbe43d72fee73908629b8de8ab77fc6599a3a7ee9a790024ffdbf5b503"),
    "passport_rev42": ("mvp03_root_review_0259/Motronic_Project_State_rev42.md",
        "8138bb2b49ca23d9db2ae0a0ba3c215d90ad76333e75841fb6ae878a9b95350f"),
    "kb44_compact_readonly_audit": ("gemini_context_rev37/KB44_ReadOnly_Audit.json",
        "2a7b9574c6bfffe9c95ff5e70076605fe80016493e83190ebd79b16225be4d51"),
}


def pinned(path, sha):
    raw=path.read_bytes()
    V.need(V.sha(raw)==sha,"stale source file "+path.name)
    return raw


def manifest_pins(raw):
    declared={line.split(None,1)[0] for line in raw.decode().splitlines() if line.strip()}
    V.need({*V.ROM_PINS.values(),V.MASK_SHA} <= declared,"missing source ROM/mask pins")


class Book:
    def __init__(self,root):
        self.archives={k:pinned(root/n,s) for k,(n,s,_) in SOURCE.items()}
        self.doc={"schema":V.WITNESS_SCHEMA,
                  "archives":{k:{"filename":Path(n).name,"sha256":s} for k,(n,s,_) in SOURCE.items()},
                  "files":{},"rows":{}}
        for k,(_,_,member) in SOURCE.items():
            if member:
                raw,_=V._member(self.archives[k],member,False)
                manifest_pins(raw)
        # The pinned Load_to_F0FC report refers to the separately pinned DOT49 input.
        # Preserve the provenance chain instead of inferring a profile from ZIP names alone.
        f=pinned(root/DOT49[0],DOT49[1])
        raw,_=V._member(f,"coord49/inputs.sha256",False)
        manifest_pins(raw)
        report,_=V._member(self.archives["load"],"README.md",False)
        V.need(DOT49[1].encode() in report,"Load_to_F0FC source chain")
        self.dot49_manifest_sha=V.sha(raw)

    def file(self,k,profile,member,sep=","):
        file_id=f"{k}:{profile}:{member}"
        gz=member.endswith(".gz")
        raw,text=V._member(self.archives[k],member,gz)
        parts=text.decode("utf-8").splitlines()
        v={"archive_id":k,"member":member,"member_sha256":V.sha(raw),"encoding":"GZIP_UTF8" if gz else "UTF8",
           "text_sha256":V.sha(text),"separator":sep,"header":parts[0] if sep else None,
           "profile_id":profile,"rom_sha256":V.ROM_PINS[profile],"mask_sha256":V.MASK_SHA}
        old=self.doc["files"].setdefault(file_id,v)
        V.need(old==v,"inconsistent source use")
        return file_id,parts,v

    def row(self,file,line,use):
        file_id,parts,f=file
        row_id=f"{file_id}#{line}"
        raw=parts[line-1]
        record=self.doc["rows"].setdefault(row_id,{"file_id":file_id,"line":line,"raw_line":raw,
                        "line_sha256":V.sha(raw.encode()),"use_ids":[]})
        qualified=f"{f['profile_id']}:{use}"
        if qualified not in record["use_ids"]:
            record["use_ids"].append(qualified)
            record["use_ids"].sort()
        return row_id

    def first(self,file,predicate):
        f,parts,h=file
        # Only selected primary rows are parsed and emitted, never entire KB tables.
        if h["separator"] is None:
            for i,s in enumerate(parts,1):
                if predicate(s):
                    return i,s
        else:
            for i,s in enumerate(parts[1:],2):
                d=V.row_fields(h,s)
                if predicate(d):
                    return i,d
        raise ValueError("wanted source witness absent: "+f)


def site(rom,address,length):
    i=int(address,16)-0x8000
    code=rom[i:i+length]
    V.need(len(code)==length,"stock code witness outside ROM")
    return {"pc":address,"source_sha256":V.sha(rom),"bytes_hex":code.hex()}


def native_ign_pair(book,file,desc,geom):
    _,parts,f=file
    pending=None
    for i,s in enumerate(parts[1:],2):
        # Filter relevant PCs before using the general CSV reader.
        col=s.split(";",4)
        if col[1]!=col[2] or col[1] not in ("a3da","a3e6") or int(col[0])<7_000_000:
            continue
        d=V.row_fields(f,s)
        if d["pc"]=="a3da":
            pending=(i,d) if int(d["w1a"])==desc else None
        elif pending:
            j,a=pending
            pending=None
            regs=[k["source_reg"].lower() for k in geom["axes"]]
            # The timing observer has CD/D2, but not D4. A D4 use proves the
            # observed R49 contribution, not an individual D4 refetch at that tick.
            raw=V.q8_8(geom,[int(a[k]) for k in regs])//256 if all(k in a for k in regs) else int(d["b49"])
            if (0<=raw<=255 and raw==int(d["b49"]) and d["next"]=="a3e9" and
                0<int(d["cycle"])-int(a["cycle"])<5000 and
                int(d["w20"])==(int(a["w20"])+30)&65535 and
                int(d["w20_after"])==(int(d["w20"])-raw)&65535):
                return j,i
    raise ValueError("cannot join ignition lookup/subtract witnesses "+file[0]+" "+hex(desc))


def profile(book,catalog,key,rom):
    geometry={m["header_cpu"]:m for m in catalog["variants"][key]["maps"]}
    items={}
    for name,g in geometry.items():
        items[name]={"map_id":g["id"],"index":g["index"],"header_cpu":name,"slot_cpu":g["slot_cpu"],
                     "body_cpu":g["body_cpu"],"geometry_status":"PINNED_STRUCTURAL_CATALOG",
                     "meaning_status":"UNKNOWN","raw_label_ru":None,"physical_label":None,"editable":False,
                     "units":{"storage":"UINT8_RAW","physical":"UNKNOWN","physical_formula":None},
                     "uses":[],"notes":[]}
    items["F838"]["notes"].append("Физическое назначение неизвестно. Отдельный заявленный вид 8×1 не переопределён этим доказательством 8×8.")
    items["EEFC"]["notes"].append("Доказаны два начальных цифровых пути. Поздняя диагностическая подстановка D0/D4 и °C не выводятся из этого приёма.")
    items["EF60"]["notes"].append("Только статическое чтение исходного кода; доказательства наблюдаемого вызова в прогоне не добавлены.")

    def add(name,caller,lookup,desc,sink_pc,sink,effect,mode,condition,sites,refs=()):
        descw=V.word(rom,desc)
        g=geometry[name]
        uid=f"{name}@{caller}/{desc}"
        uniq=dict(sites)
        use={"id":uid,"caller_pc":caller,"lookup_pc":lookup,"descriptor_cpu":desc,
             "descriptor_word":f"{descw:04X}","sink_pc":sink_pc,"sink":sink,"effect":effect,
             "formula":V.EFFECT_EXPRESSION[effect],"lookup_algorithm":V.LOOKUP_SPEC["id"],
             "evidence_level":mode,"condition":condition,
             "axes":[{"reg":ax["source_reg"],"encoding":"RAW8","physical_units":"UNKNOWN"} for ax in g["axes"]],
             "opcodes":[site(rom,pc,n) for pc,n in sorted(uniq.items())],
             "witnesses":[book.row(f,line,uid) for f,line in refs]}
        items[name]["uses"].append(use)
        items[name]["meaning_status"]="CONTEXTUAL_RAW_USE"
        items[name]["raw_label_ru"]=RAW_LABEL[name]

    temp=book.file("v40",key,f"docs_ledger/v40/{key}.csv.gz")
    line,d=book.first(temp,lambda d:d["kind"]=="1" and d["adc_iat"]=="63")
    for axis,q,col in (("adc_iat","map_qiat","out_iat"),("adc_ect","map_qect","out_ect")):
        out=V.q8_8(geometry["EEFC"],[int(d[axis])])
        V.need(int(d[q])==out and int(d[col])==out//256,"original EEFC row mismatch")
    add("EEFC","8C7D","8C7D","81E4","8C80","RD0 <- R49; R27 <- BYTE[463C]",
        "HIGH8_TO_DEST","ARCHIVED_ISOLATED","Начальная публикация 8C74–8C8E; вход BYTE[463C].",
        [("8C74",4),("8C78",5),("8C7D",3),("8C80",3)],[(temp,line)])
    add("EEFC","8C88","8C88","81E4","8C8B","RD4 <- R49; R27 <- BYTE[463D]",
        "HIGH8_TO_DEST","ARCHIVED_ISOLATED","Та же начальная цепочка; вход BYTE[463D], тот же дескриптор 81E4.",
        [("8C74",4),("8C83",5),("8C88",3),("8C8B",3)],[(temp,line)])

    threshold=book.file("v29",key,f"docs_ledger/v29/{key}.restore.csv")
    i,r=book.first(threshold,lambda d:d["d4"]=="133")
    q=V.q8_8(geometry["EF24"],[133])
    V.need(q==int(r["actual_q8"])==int(r["expected_q8"]) and int(r["errors"])==0
           and int(r["cd_at_or_below_to_97a8"])==q//256+1
           and int(r["cd_above_to_979b"])==255-q//256,"EF24 threshold mismatch")
    add("EF24","976F","976F","81EC","9775","Ветвление сравнения R49 с RCD: 97A8 / 979B",
        "CD_BRANCH","ARCHIVED_ISOLATED",
        "В исходном harness задан R1A=81EC и B6.2=B6.1=1. Порог состояния, не целевые обороты.",
        [("976C",3),("976F",3),("9772",3),("9775",2)],[(threshold,i)])
    V.need(rom[0x1643:0x164c].hex()=="5d32491cc301d2441c", "EF60 opcode/operand mismatch")
    add("EF60","9640","9640","81F6","9647","WORD[44D2] <- R1C",
        "U8_TIMES_50","STOCK_STATIC_ONLY","963C загружает 81F6, 9643 выполняет MULUB; применение на автомобиле не установлено.",
        [("963C",4),("9640",3),("9643",4),("9647",5)])

    mapcode=book.file("load",key,"bounds.cpp",None)
    i,_=book.first(mapcode,lambda s:"mode&2?0xf0bb:mode&1?0xf0da:0xf0fc" in s)
    mtest=book.file("load",key,f"{key}.bounds.csv")
    j,r=book.first(mtest,lambda d:d["suite"]=="map_and_product")
    V.need(int(r["errors"])==0 and int(r["cases"])==896,"F0BB/F0DA aggregated proof mismatch")
    fuelops=[("9A40",4),("9A44",3),("9A47",4),("9A4B",3),("9A4E",4),("9A52",3),("9A55",4)]
    for name,desc,cond in (
        ("F0BB","8224","B6.1=1 имеет приоритет, включая B6.0=1."),
        ("F0DA","8226","B6.1=0 и B6.0=1."),
    ):
        add(name,"9A52","9A52",desc,"9A55","32-битное R1E:R1C", "U16_PRODUCT",
            "STATIC_AND_ISOLATED_SUMMARY",
            cond+" Исходная разметка и агрегат изолированных проверок; естественный вызов в этом источнике не заявлен.",
            fuelops,[(mapcode,i),(mtest,j)])
    chain=book.file("load",key,f"final_{key}/chain.csv")
    i,d=book.first(chain,lambda x:x["pc"]=="9a55" and int(x["next_pc"])==0x9a59 and not (int(x["b6"])&3)
                  and x["d2"]!=x["d3"] and
                  V.q8_8(geometry["F0FC"],[int(x["cd"]),int(x["d2"])])!=
                  V.q8_8(geometry["F0FC"],[int(x["cd"]),int(x["d3"])]))
    q=V.q8_8(geometry["F0FC"],[int(d["cd"]),int(d["d2"])])
    V.need(int(d["r48"])==q and int(d["product_after"])==int(d["r1e"])*q,
           "native F0FC product mismatch")
    add("F0FC","9A52","9A52","8228","9A55","32-битное R1E:R1C", "U16_PRODUCT",
        "ARCHIVED_NATIVE","B6.1=0 и B6.0=0. D2 участвует, D3 в этом случае не даёт наблюдаемого R48.",
        fuelops,[(chain,i)])

    alpha=book.file("v28",key,f"docs_ledger/v28/{key}.csv")
    i,d=book.first(alpha,lambda x:x["cd"]=="37" and x["cb"]=="45")
    q=V.q8_8(geometry["F20A"],[37,45])
    V.need(q==int(d["vm_q8"])==int(d["oracle_q8"]) and int(d["ram4663"])==q//256,"F20A archived row mismatch")
    gate=book.file("v28",key,f"docs_ledger/v28/{key}.gate3.csv")
    j,d=book.first(gate,lambda x:x["r27"]=="0" and x["cd"]=="37" and x["cb"]=="160")
    V.need(d["stop_pc"]=="c33e" and int(d["r49"])==int(d["ram4663"])==
           V.q8_8(geometry["F20A"],[37,160])//256,"F20A RAW-source gate mismatch")
    add("F20A","C316","C316","823A","C319","BYTE[4663] <- R49", "HIGH8_TO_DEST",
        "ARCHIVED_ISOLATED","При R27.0=0 выполняется CD×CB; другие ветви R27 не являются этой картой.",
        [("C30F",3),("C312",4),("C316",3),("C319",5)],[(alpha,i),(gate,j)])

    orientation=book.file("v29",key,f"docs_ledger/v29/{key}.orientation.csv")
    i,d=book.first(orientation,lambda x:x["desc"]=="8252" and x["table_cpu"]=="f3ab")
    V.need(d["cases"]=="65536" and d["errors"]=="0","invalid F3AB isolated 363D lookup witness")
    add("F3AB","A2D0","A3DA","8252","A3E6","Вклад в RAW R20 через A3DA", "RAW_TIMING_ACC",
        "STATIC_AND_ISOLATED_SUMMARY",
        "Ветка A2C2 с B6.0=1. Сохранился изолированный lookup и статический маршрут; не заявлена естественная активация этой ветки.",
        [("A2C5",4),("A2C9",3),("A2D0",2),("A3DA",3),("A3DD",5),("A3E2",4),("A3E6",3)],
        [(orientation,i)])
    # Hold, step and high fixtures are distinct blocks even when raw bytes match.
    modes={mode:book.file("ign",key,f"v3-{mode}-{key}/native_ign.csv",";") for mode in ("hold","step","high")}
    for name,desc,caller,mode,cond,addrs in [
        ("F38F","824E","A2BE","hold","В наблюдаемом hold выбран 824E; это одна ветвь A2B7–A2BE.",[("A2B7",4),("A2BB",3)]),
        ("F321","8258","A304","hold","В наблюдаемом hold в A304 остаётся 8258; вклад через D4.",[("A2EB",4),("A2EF",3)]),
        ("F425","8254","A2D0","step","Наблюдалась ветка A2C2 с B6.0=0: 8252+2; оси CD×D2.",[("A2C5",4),("A2C9",3),("A2CC",4)]),
        ("F337","825A","A304","step","В наблюдаемой ветке A300 после сравнений CD/D2 выбирается 8258+2.",[("A2EB",4),("A2F2",5),("A2F9",5),("A300",4)]),
        ("F351","8256","A2E3","high","В наблюдаемом high достигнут дополнительный вклад A2DF при сравнении D2 и BYTE[R68+4B].",[("A2D8",5),("A2DD",2),("A2DF",4)]),
    ]:
        f=modes[mode]
        a,b=native_ign_pair(book,f,int(desc,16),geometry[name])
        add(name,caller,"A3DA",desc,"A3E6","Вклад в RAW R20 через A3DA", "RAW_TIMING_ACC",
            "ARCHIVED_NATIVE",cond+" В градусы/время не переводится."+
            (" D4 берётся из геометрии; в этой RAW-трассе значения D4 нет." if geometry[name]["axes"][0]["source_reg"]=="D4" else ""),
            addrs+[(caller,2),("A3DA",3),("A3DD",5),("A3E2",4),("A3E6",3)],[(f,a),(f,b)])

    idle=book.file("idle",key,f"native_{key}/idle_upstream.csv",";")
    i,d=book.first(idle,lambda x:x["pc"]=="b880" and not(int(x["b6"])&2) and x["next"]=="b885")
    q=V.q8_8(geometry["F838"],[int(d["cd"]),int(d["d2"])])
    V.need(int(d["r49"])==int(d["ram46d0_after"])==q//256,"F838 RAW witness mismatch")
    r47=book.file("v47",key,"README.md",None)
    j,_=book.first(r47,lambda s:s.startswith("XDF conflict 7840/784C"))
    add("F838","B876","B876","829E","B880","BYTE[46D0] <- R49 (вид 8×8)", "HIGH8_TO_DEST",
        "ARCHIVED_NATIVE","B6.1=0; 8×8 CD×D2. При B6.1=1 ветка B87B использует байт [R68+D8], не карту.",
        [("B86F",3),("B872",4),("B876",3),("B87B",5),("B880",5)],[(idle,i),(r47,j)])

    extra=book.file("dot54",key,f"coord54/{key}.extra.csv")
    live=book.file("dot54",key,f"coord54/{key}/extra_maps.csv",";")
    for name,desc,pre,caller,consumer,after,reg,out,width,effect,store_len in [
        ("F8B8","8268","A4C1","A4C5","A4C8","a4cd","d4","w4622",8,"HIGH8_TO_DEST",5),
        ("F8C4","82CA","9357","935B","935E","9361","c9","r54",16,"Q8_8_TO_R54",3),
    ]:
        i,d=book.first(extra,lambda x:x["table"].upper()==name and x["axis_raw"]=="25")
        q=V.q8_8(geometry[name],[25])
        V.need(d["errors"]=="0" and int(d["oracle_q8"])==int(d["actual_q8"])==q
               and int(d["output_register"])==(q if width==16 else q//256),"DOT54 isolated Q8.8 witness mismatch")
        j,d=book.first(live,lambda x:x["pc"]==after)
        q=V.q8_8(geometry[name],[int(d[reg])])
        V.need(int(d["r48"])==q and int(d[out])==(q if width==16 else q//256),
               "DOT54 native publication mismatch")
        add(name,caller,caller,desc,consumer,"WORD R54" if width==16 else "BYTE[4622]",effect,
            "ARCHIVED_NATIVE","Подтверждено на исходном caller. Физическое назначение входного регистра не установлено.",
            [(pre,4),(caller,3),(consumer,store_len)],[(extra,i),(live,j)])
    return {"profile_id":key,"rom_sha256":V.ROM_PINS[key],"mask_sha256":V.MASK_SHA,
            "mode":"ORIGINAL_7951_STOCK_VM_MODEL_ONLY","maps":list(items.values())}


def build(root):
    context={k:{"sha256":V.sha(pinned(root/n,s)),"kind":"REFERENCE_ONLY_NOT_PROOF"} for k,(n,s) in CONTEXT.items()}
    raw= (root/CATALOG_FILE).read_bytes()
    c=V.check_catalog(raw)
    rom={p:pinned(root/n,V.ROM_PINS[p]) for p,n in ROM_FILES.items()}
    mask=pinned(root/MASK_FILE,V.MASK_SHA)
    b=Book(root)
    context["load_replay_upstream"]={"archive_sha256":DOT49[1],"input_manifest_sha256":b.dot49_manifest_sha}
    overlay={p:profile(b,c,p,r) for p,r in rom.items()}
    witnesses=V.encode(b.doc)
    delta=V.encode({"schema":V.SCHEMA,"structural_sha256":V.CATALOG_SHA,"witnesses_sha256":V.sha(witnesses),
                    "editable":False,"variants":overlay,"context":context,"lookup_algorithm":V.LOOKUP_SPEC})
    counts={}
    for p,r in rom.items():
        view=V.load(raw,delta,witnesses,r,mask,trusted_delta_sha256=V.sha(delta),expected_profile=p)
        counts[p]={"structures":len(view["maps"]),
                   "contextual":sum(bool(m["uses"]) for m in view["maps"]),
                   "unknown":sum(not m["uses"] for m in view["maps"]),
                   "use_sites":dict(Counter(u["evidence_level"] for m in view["maps"] for u in m["uses"]))}
    report={**V.verify_originals(witnesses,b.archives),"profiles":counts,"semantic_delta_sha256":V.sha(delta),
            "witnesses_sha256":V.sha(witnesses),"new_vm_runs":0,"geometry_sweep_repeated":False}
    return delta,witnesses,V.encode(report)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True,help="output directory")
    a=ap.parse_args()
    delta,witnesses,report=build(a.root)
    a.out.mkdir(exist_ok=True)
    for n,b in (("semantic_delta.json",delta),("witnesses.json",witnesses),("report.json",report)):
        with (a.out/n).open("xb") as f:
            f.write(b)
    print(report.decode(),end="")
