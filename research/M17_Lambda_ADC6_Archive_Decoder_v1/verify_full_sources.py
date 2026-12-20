"""Rebuild the exact projection and independently resolve named PRG job/matrix from original containers."""
import argparse
from pathlib import Path
import struct
from project_sources import MASK_SHA, ROM_SHA, PRG_SHA, RATIO_PRG_SHA, pin, source_projection, canon, sha
from replay_adc6 import CHECKPOINT_SHA, CHECKPOINT_BYTES, read_checkpoint
from decode_adc6 import require

def resolve(original):
    v=original[:160]+bytes(x^0xF7 for x in original[160:])
    word=lambda q,p:struct.unpack_from("<I",q,p)[0]
    jobs_table=word(original,0x88)
    jobs_count=word(original,jobs_table)
    job_map = {}
    for i in range(jobs_count):
        at=jobs_table+4+68*i
        name=v[at:at+64].split(b"\0",1)[0].decode("ascii")
        require(name not in job_map, "DUPLICATE_SOURCE_JOB")
        job_map[name]=(at,word(v,at+64))
    p=word(original,0x84)
    matrix = None
    for i in range(word(v,p)):
        at=p+4+80*i
        if v[at:at+64].split(b"\0",1)[0]==b"BETRIEBSWMATRIX":
            start,zero,width,rows=struct.unpack_from("<4I",v,at+64)
            require(width==8 and rows in (10,6) and zero==0, "MATRIX_DIMENSIONS")
            matrix=(at,start,{})
            j=start
            for k in range(rows+1):
                fields=[]
                row_at=j
                for _ in range(width):
                    end=v.index(0,j)
                    fields.append(v[j:end].decode("ascii"))
                    j=end+1
                if k==0:
                    require(tuple(fields)==("NAME","QUELLE","ZELLE","ORD","TYP","FAKT_A","FAKT_B","EINH"),"MATRIX_HEADER")
                else:
                    require(fields[0] not in matrix[2],"DUPLICATE_OPERATING_VALUE")
                    matrix[2][fields[0]]=(row_at,fields)
    require(matrix is not None,"OPERATING_MATRIX_MISSING")
    return job_map,matrix

def main():
    p=argparse.ArgumentParser()
    for k in ("dot47","prg","ratio-prg","rom","mask","checkpoint"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    original=pin(a.prg,PRG_SHA,118169)
    ratio=pin(a.ratio_prg,RATIO_PRG_SHA,112127)
    rom=pin(a.rom,ROM_SHA,32768)
    mask=pin(a.mask,MASK_SHA,8192)
    checkpoint=pin(a.checkpoint,CHECKPOINT_SHA,CHECKPOINT_BYTES)
    projection,roles=source_projection(a.dot47,a.prg,a.mask,a.rom)
    require(projection==checkpoint,"PROJECTION_REBUILD")
    jobs,(td,start,rows)=resolve(original)
    ratio_jobs,(_,_,ratio_rows)=resolve(ratio)
    require(len(jobs)==34 and len(ratio_jobs)==30 and jobs["STATUS_L_SONDE"]==(0x9B6C,0x62D5)
            and (td,start)==(0x13061,0x9F28) and rows["L_Sonde"]==(0xA063,["L_Sonde","ADC","0x06","HL","1","0.00125","0","V"])
            and "STATUS_L_SONDE" not in ratio_jobs and "L_Sonde" not in ratio_rows,"SOURCE_JOB_AND_MATRIX")
    require(rom[0x80]==0xfb and mask[0xbb7:0xbbc]==bytes.fromhex("b30180801c"), "MASK_FB_TYPE_SOURCE")
    files,_=read_checkpoint(checkpoint)
    require(files==roles,"SEALED_ROLE_BYTE_PARITY")
    print(canon({"source_verification":"PASS", "role_byte_parity":len(roles),
                 "same_projection_sha256":sha(projection),
                 "normal_prg_job_directory_entries":len(jobs),"ratio_prg_job_directory_entries":len(ratio_jobs),
                 "ratio_prg_has_L_Sonde":False,"prg_source_table_descriptor_hex":f"{td:x}",
                 "prg_source_job_hex":"62d5","prg_source_cell_offset_hex":"a063",
                 "external_rom_cpu_8080_hex":"fb","mask_cpu_2bb7_hex":"b30180801c",
                 "new_VM_runs":0,"physical_sessions":0}).decode("ascii"),end="")
if __name__=="__main__":
    main()
