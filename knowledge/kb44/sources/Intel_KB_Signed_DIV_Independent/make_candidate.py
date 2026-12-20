from pathlib import Path
s=Path('../coord47/candidate/core58.inc').read_text()
assert s.count('TMP2 < -32768')==4
assert s.count('int16_t(TMP2) < -128')==4
s=s.replace('TMP2 < -32768','TMP2 < -32767').replace('int16_t(TMP2) < -128','int16_t(TMP2) < -127')
p=Path('candidate');p.mkdir(exist_ok=True);(p/'core58.inc').write_text(s)
