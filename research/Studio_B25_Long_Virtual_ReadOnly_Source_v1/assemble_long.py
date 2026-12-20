from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path

OLD="f1644d9acfe2116d1602d32bb872068d4401bb40a98920570b97735c4a2b87d2"
def h(x):return sha256(x).hexdigest()
def main():
 p=ArgumentParser();p.add_argument("authorised_base",type=Path);a=p.parse_args()
 here=Path(__file__).parent
 base=a.authorised_base.read_bytes()
 if h(base)!=OLD:raise ValueError("EXACT_SHORT_STUDIO_BASE_REQUIRED")
 panel=(here/"long_panel.html").read_bytes()
 js=(here/"long_panel.js").read_bytes()
 marker=b"<section id=\"m31LPanel\""
 insertion=(panel+b"<script>\n"+js+b"</script>\n")
 close=base.rindex(b"</html>")
 new=base[:close]+insertion+base[close:]
 if new.replace(insertion,b"",1)!=base or base.count(marker) or b"</script>" in js:
  raise ValueError("NEITHER_OLD_UI_NOR_RUNTIME_MAY_CHANGE")
 with (here/"START_RU.html").open("xb") as f:f.write(new)
 print(h(new))
if __name__=="__main__":main()
