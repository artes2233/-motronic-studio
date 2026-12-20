#!/usr/bin/env python3
"""Package the single matched checkpoint, without starting any process."""
import argparse,json
from pathlib import Path
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED
from launch_pair import HERE,canon,reg,sha,digest,ROLES,need
def pack(capture,out):
    receipt=reg(capture/"pair_receipt.json",16384);o=json.loads(receipt)
    files={"pair_receipt.json":receipt}
    for x in o["runs"]:
        case=x["case"]
        std=reg(capture/case/"worker.stdout",8192)
        need(digest(std)==x["worker_stdout"],"EXACT_STDOUT_DIGEST")
        files[case+"/worker.stdout"]=std
        for n,v in x["native"].items():
            b=reg(capture/case/"native"/n,ROLES[n]);need(digest(b)==v,"EXACT_NATIVE_DIGEST")
            files[case+"/native/"+n]=b
    for n,k in {"f482_fixed_observer":524288,"f482_recipe.inc":14000,"input_tape.csv":73195,
                "prepare_fixed.py":20000,"source_pins.txt":4096,"launch_pair.py":24000,"pack_raw.py":14000}.items():
        files[n]=reg(HERE/n,k)
    readme=f"""# Motronic 405: сырой M14 checkpoint F425/F482

Статус захвата: {o['status']}. Процессов модели в этом захвате: {len(o['runs'])}. Квитанция: {sha(receipt)}.

Исходные ROM и маска проверены до/после, в ZIP не вложены. A = штатная модель, B запускается только после точного побайтного совпадения пяти нативных ролей A с принятым M13. B допускает только возврат 67 вместо исходных 66 в одном подтверждённом операнде на точном PC, такте и шаге. Это приватное представление чтения в процессе модели, не запись памяти, не модификация файла, не физическая настройка. Снятие относится только к представлению чтения, а не к состоянию модели. K-line, транспорт, оригинальный или изменённый BIN не экспортируются.

Это первичный сырой checkpoint, а не заключение о влиянии. A/B снабжены отдельными run-id, nonce, квитанциями процесса и SHA нативных файлов. Переоткрытие архива не запускает модели и не выдаётся за новый запуск. M13 reference SHA {o['pinned_M13_capture_sha256']}.
"""
    files["README_RU.md"]=readme.encode("utf-8")
    files["SHA256SUMS.txt"]="".join(f"{sha(b)}  {n}\n" for n,b in sorted(files.items())).encode()
    with ZipFile(out,"x",compression=ZIP_DEFLATED,compresslevel=9) as z:
        for n,b in sorted(files.items()):
            k=ZipInfo(n,(2026,12,17,0,0,0));k.create_system=3
            k.external_attr=((0o100755 if n=="f482_fixed_observer" else 0o100644)<<16)
            z.writestr(k,b,compress_type=ZIP_DEFLATED,compresslevel=9)
    with ZipFile(out) as z:
        need(z.testzip() is None and {n:z.read(n) for n in z.namelist()}==files,"CLEAN_ROLE_AND_CRC_REOPEN")
    print(sha(out.read_bytes()),out,out.stat().st_size,len(files))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("capture","out"):p.add_argument(n,type=Path)
    a=p.parse_args();pack(a.capture,a.out)
