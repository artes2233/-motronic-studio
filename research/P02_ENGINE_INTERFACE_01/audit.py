import csv, hashlib, io, json, math, sys, zipfile
from pathlib import Path
p=Path(sys.argv[1]); sha=hashlib.sha256(p.read_bytes()).hexdigest()
assert sha=='e96ea8834f0694ac589aae6520de8e8775b65673b1d32638f4fac72f3e6de59c'
with zipfile.ZipFile(p) as z:
    assert z.testzip() is None
    manifest=[line.split() for line in z.read('SHA256SUMS.txt').decode().splitlines() if line.strip()]
    for h,n in manifest: assert hashlib.sha256(z.read(n.lstrip('*'))).hexdigest()==h
    rows=list(csv.DictReader(io.StringIO(z.read('scenario.csv').decode())))
    feedback=list(csv.DictReader(io.StringIO(z.read('feedback.csv').decode())))
    assert len(rows)==2000 and len(feedback)==1500
    assert all(math.isfinite(float(v)) for r in rows for v in r.values())
    assert all(abs(float(r['time_s'])-(i+1)*.01)<1e-9 for i,r in enumerate(rows))
    factor=1.18*.0025*.75/(4*math.pi)*2*math.pi/60
    prev=0.; old=[]; end=[]
    for r in rows:
        f,rpm,air=map(float,(r['filling'],r['rpm'],r['air_kg_s']))
        old.append(abs(air-factor*f*prev)); end.append(abs(air-factor*f*rpm)); prev=rpm
    assert max(old)<1e-12
    assert max(end)>1e-6
    out={'task_id':'P02-ENGINE-INTERFACE-01','passport':'0BD 15:40','input_sha256':sha,'status':'VERIFIED_HOST_ARCHIVE','manifest_count':len(manifest),'crc_count':len(z.namelist()),'rows':len(rows),'feedback_rows':len(feedback),'dt_s':.01,'max_air_residual_previous_rpm_kg_s':max(old),'max_air_residual_end_rpm_kg_s':max(end),'rows_end_rpm_residual_gt_1e-6':sum(x>1e-6 for x in end),'first_row':rows[0],'fields':list(rows[0]),'feedback_fields':list(feedback[0]),'missing':['TPS','lambda','AFR','ADC_RAW','ECU_tick','ECU_PC','profile_id'],'limits':'Synthetic model only. No firmware, VM or hardware execution. No sensor transfer functions. No physical calibration.'}
    print(json.dumps(out,indent=2))
