"""Only construct a reproducible, portable result envelope from captured VM output."""
import hashlib
SHAPES={'trace.csv':'trace_csv','adc_requests.csv':'audit_csv','mux_publications.csv':'mux_publications_csv'}
def attach(r,*,mode,config,source_pins,scenario_sha256,commands=None):
    descriptors={}
    for name,key in SHAPES.items():
        if key in r:
            b=r[key].encode('ascii')
            descriptors[name]=dict(sha256=hashlib.sha256(b).hexdigest(),bytes=len(b))
    if 'trace.csv' not in descriptors:raise ValueError('missing archive trace')
    r['share_manifest']={
        'schema':'motronic405-share/v1','source_mode':mode,'physical_measurement':False,
        'units':'raw model observations; oscillator-equivalent model ticks, not measured seconds',
        'scenario_sha256':scenario_sha256,'inputs_sha256':source_pins,'config':config,
        'summary':r['summary'],'manual_commands':commands or [],'files':descriptors,
    }
    return r
