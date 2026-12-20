"""Apply narrowly scoped UI extension to the accepted exact WinScenario64 HTML."""
from pathlib import Path
import hashlib,sys
d=Path(__file__).resolve().parent
src=Path(sys.argv[1]).read_bytes()
assert hashlib.sha256(src).hexdigest()=='e91abee89d4467ce378988ebaab9aff0ceaaf37d0ff2323151ae758515c5c257'
s=src.decode()
assert s.count('<script>')==2 and s.count('</html>')==1
s=s.replace('<script>',(d/'native_section.html').read_text()+'<script>',1)
s=s.replace('</html>','<script>\n'+(d/'native_detail.js').read_text()+'\n'+(d/'native_ui.js').read_text()+'\n</script>\n</html>')
with Path(sys.argv[2]).open('xb') as f:f.write(s.encode())
