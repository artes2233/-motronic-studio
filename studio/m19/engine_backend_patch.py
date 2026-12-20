"""Anchored extension to the existing fresh runner, no new worker or endpoint."""
import hashlib
FRESH_SHA="e6d9950b1a328d0acc437987b72b4bbed396e66506912ca4a22a0670ba3576ac"

def once(s,a,b):
    if s.count(a)!=1:raise ValueError("ENGINE_PATCH_ANCHOR:"+repr(a[:80]))
    return s.replace(a,b,1)

def patch(blob):
    if hashlib.sha256(blob).hexdigest()!=FRESH_SHA:raise ValueError("ENGINE_FRESH_BRIDGE_PREIMAGE")
    s=blob.decode("utf-8")
    at="import native_ui_window_shared as windows\n"
    s=once(s,at,at+"import engine_plan as engine_plans\n")
    at="    global RENDERER\n"
    s=once(s,at,"    if type(c) is dict and c.get('schema')==engine_plans.SCHEMA:\n        return engine_plans.rendered(c)\n"+at)
    s=once(s,"def analyze(files,ids,journal_out=None):","def analyze(files,ids,journal_out=None,*,rom=None):")
    at="    config,terminal,native=source_check(files)\n"
    s=once(s,at,at+'''    projection_name=engine_plans.MEMBER
    if config.get("schema")==engine_plans.SCHEMA:
        from engine_profile import qualify
        proof,body=qualify(files,config,terminal,ids,rom)
        if projection_name in files:need(files[projection_name]==body,"ENGINE_PROJECTION_RECONSTRUCTION")
        else:files[projection_name]=body
        native["combined_engine"]=proof
    else:need(projection_name not in files,"ENGINE_PROJECTION_ON_OTHER_PROFILE")
''')
    s=once(s,'        need(len(names)==len(set(names)) and set(names)==EXPORT_NAMES|{"manifest.json"},"ZIP_ROLE_SET")',
              '        standard=EXPORT_NAMES|{"manifest.json"}\n'
              '        need(len(names)==len(set(names)) and set(names) in (standard, standard|{engine_plans.MEMBER}),"ZIP_ROLE_SET")')
    s=once(s,"def verify_bundle(path,trusted_receipt):","def verify_bundle(path,trusted_receipt,*,rom=None):")
    s=once(s,'    working={k:b for k,b in files.items() if k.startswith("observed/") or k in ("scenario.json","input_tape.csv")}\n'
             '    src,ident,terminal,proof,summary,_=analyze(working,ids)',
             '    working={k:b for k,b in files.items() if k.startswith("observed/") or\n'
             '             k in ("scenario.json","input_tape.csv",engine_plans.MEMBER)}\n'
             '    src,ident,terminal,proof,summary,_=analyze(working,ids,rom=rom)\n'
             '    need((engine_plans.MEMBER in files)==("combined_engine" in proof),"ENGINE_EXPORT_PROJECTION_ROLE")')
    s=once(s,'            "receipt":trusted_receipt,"terminal":terminal,"verification":"exact native CSV reconstruction and independent launcher digest"}',
             '            "receipt":trusted_receipt,"terminal":terminal,"verification":"exact native CSV reconstruction and independent launcher digest",\n'
             '            **({"engine":proof["combined_engine"]} if "combined_engine" in proof else {})}')
    at="    def window(self,start,end,series,limit):\n"
    s=once(s,at,at+'''        if series==engine_plans.SERIES:
            stored=getattr(self,"engine_projection",None)
            need(stored is not None,"ENGINE_PROJECTION_NOT_QUALIFIED")
            need(type(start) is int and start==0 and type(end) is int and end==self.proof["terminal_tick"] and
                 type(limit) is int and limit==2000,"ENGINE_PROJECTION_EXACT_BOUNDARY")
            return {**self.receipt,"projection_sha256":sha(stored),"projection_canonical":stored.decode("ascii")}
''')
    s=once(s,"        self.current=None\n    def close(self):","        self.current=None\n        self.engine_nonces=set()\n    def close(self):")
    at="    def run(self,config):\n"
    s=once(s,at,'''    def preflight_engine(self,config):
        prepared=render(config)
        nonce=config["request_nonce"]
        need(nonce not in self.engine_nonces,"ENGINE_REQUEST_NONCE_ALREADY_USED")
        need(len(self.engine_nonces)<256,"ENGINE_REQUEST_NONCE_LIMIT_RESTART_LOCAL_LAUNCHER")
        return prepared
'''+at)
    a='''        self.close() # invalidate any result on every new attempt, including failed attempts
        cfg,tape,h=render(config)
'''
    s=once(s,a,'''        if type(config) is dict and config.get("schema")==engine_plans.SCHEMA:
            cfg,tape,h=self.preflight_engine(config)
            self.close()
            self.engine_nonces.add(config["request_nonce"])
        else:
            self.close() # preserve legacy stock behavior
            cfg,tape,h=render(config)
''')
    s=once(s,"src,ident,terminal,proof,summary,raw=analyze(files,ids,gz)","src,ident,terminal,proof,summary,raw=analyze(files,ids,gz,rom=self.rom)")
    at="            self.current=Capture(job,ids,rec,summary,raw,terminal)\n"
    s=once(s,at,at+'''            if engine_plans.MEMBER in files:
                self.current.engine_projection=files[engine_plans.MEMBER]
''')
    compile(s,"fresh_bridge.py","exec")
    return s.encode("utf-8")

