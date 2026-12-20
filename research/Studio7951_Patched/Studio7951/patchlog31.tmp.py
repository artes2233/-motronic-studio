from pathlib import Path
p=Path('Logs.cs');s=p.read_text().replace('public int b7=-1','public int? a4114,correction; public int b7=-1').replace('if(ext){int delta','if(ext){q.a4114=SignedWord(val(15));q.correction=val(13);int delta')
s=s.replace('+"\\n"+OxygenState(q)+"\\nAFR','+"\\n"+OxygenState(q)+(q.a4114.HasValue?"    •    44DE "+q.correction+"   4114 "+q.a4114+(i>0&&data[i-1].a4114!=q.a4114?" (изменение)":""):"")+"\\nAFR')
s=s.replace('  var r=ReadLog(new StringReader(s));ShowSamples','''  var r=ReadLog(new StringReader(s));
  Require(r.data[0].a4114==-1&&r.data[1].a4114==0,"signed adaptation");
  var full=s.Replace("utc;","reg_b7;reg_c1;reg_c2;reg_c5;reg_bd;utc;").Replace("2026-","64;39;17;0;0;2026-");
  r=ReadLog(new StringReader(full));Require(OxygenState(r.data[0]).Contains("C2.4"),"CSV gates");ShowSamples''')
p.write_text(s)
