"""Refactor generic code out of the exact archived projection/window, retaining its pins."""
from pathlib import Path
import hashlib
import sys

HERE=Path(__file__).resolve().parent

def sha(b):return hashlib.sha256(b).hexdigest()
def verified(path,want):
    b=path.read_bytes()
    if sha(b)!=want:raise ValueError("upstream SHA "+path.name)
    return b.decode("utf-8")

def swap(s,a,b):
    if s.count(a)!=1:raise ValueError("missing/ambiguous upstream anchor")
    return s.replace(a,b,1)

def prepare(source,out):
    raw=verified(source/"full_journal.py","7ce71c5ba240cb4781df822359b389eb70530742589e5b2bbf2668e02ad15946")
    start=raw.index(" data={}")
    end=raw.index(" out_receipts=[]")
    old=raw[start:end]
    generic=swap(old," n=report['events']\n if n!=146739 or set(data)!=set(range(1,n+1)):fail('SEQ_GAP_OR_COUNT')",
        " if set(data)!=set(range(1,n+1)):fail('SEQ_GAP_OR_COUNT')")
    generic=swap(generic,"m['files'][member]['sha256']","member_sha")
    generic=swap(generic,"  reader=csv.DictReader(raw[member].decode().splitlines(),delimiter=';')","  member_sha=sha(raw[member])\n  reader=csv.DictReader(raw[member].decode().splitlines(),delimiter=';')")
    generic=swap(generic," if dict(counts)!=report['counts']:fail('COUNTS')"," if dict(counts)!=expected_counts:fail('COUNTS')")
    generic=swap(generic," if pairs!=report['word_witnesses']:fail('PAIR_COUNT')",
        " if expected_pairs is not None and pairs!=expected_pairs:fail('PAIR_COUNT')")
    fn="def project_raw(raw,ident,n,expected_counts,expected_pairs=None):\n"+generic+" return data,counts,pairs,adjacent_only\n"
    raw=swap(raw,old," n=report['events']\n if n!=146739:fail('ARCHIVE_EVENT_COUNT')\n data,counts,pairs,adjacent_only=project_raw(raw,ident,n,report['counts'],report['word_witnesses'])\n")
    raw=swap(raw,"def emit(data,summary,outpath=None):",fn+"def emit(data,summary,outpath=None):")
    wnd=verified(source/"native_ui_window.py","50cfe0679995f942931e77e894fa9c40e4c9c9cb936ede9496b6d35b5f3efa33")
    block=" sb=pathlib.Path(summary_path).read_bytes()\n if sha(sb)!=SUM_SHA:bad('SUMMARY_SHA')\n sm=json.loads(sb)\n"
    wnd=swap(wnd,block,"")
    wnd=swap(wnd,"def window(gz_path,summary_path,start,end,fields=None,max_points=400):",
        "def window(gz_path,summary_path,start,end,fields=None,max_points=400):\n"+block+
        " return _window_trusted(gz_path,sm,start,end,fields,max_points)\n"+
        "def _window_trusted(gz_path,sm,start,end,fields=None,max_points=400,extra_pins=()):\n pins=PINS+list(extra_pins)")
    wnd=swap(wnd,"for k in PINS):bad('FOREIGN_RUN_OR_PINS')","for k in pins):bad('FOREIGN_RUN_OR_PINS')")
    wnd=swap(wnd,"sm.get(k) for k in PINS+['jsonl_sha256'","sm.get(k) for k in pins+['jsonl_sha256'")
    for name,s in (("full_journal_shared.py",raw),("native_ui_window_shared.py",wnd)):
        with (out/name).open("x",encoding="utf-8",newline="\n") as f:f.write(s)

if __name__=="__main__":
    prepare(Path(sys.argv[1]),Path(sys.argv[2]))

