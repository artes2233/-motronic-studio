from pathlib import Path
p=Path(__file__).resolve().parent
s=(p/'ui.html.in').read_text();s=s.replace('/*ENGINE*/',(p/'engine.js').read_text()).replace('/*CORE*/',(p/'workbench.js').read_text());(p/'START.html').write_text(s,encoding='utf-8',newline='\n')
