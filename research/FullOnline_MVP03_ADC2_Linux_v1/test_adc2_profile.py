"""Post-capture validations and mutations only; this suite cannot run a worker."""
import argparse
import unittest
from pathlib import Path
import fresh_bridge as F
import adc2_profile as P

def changed(b,line,old,new):
    x=F.lines(b)
    before=x[line-1]
    assert before.endswith(old) or old in before
    x[line-1]=before.replace(old,new,1)
    assert x[line-1]!=before
    return ("\n".join(x)+"\n").encode("ascii")

class Gates(unittest.TestCase):
    def test_domain_and_renderer(self):
        for v in (512,617,767):
            c=P.bench(v)
            self.assertEqual(P.match(c),v)
            cfg,tape,h=F.render(c)
            self.assertEqual(F.parse(cfg),c)
            self.assertEqual(h,P.HORIZON)
            a=[x for x in F.lines(tape) if ";ADC;" in x]
            self.assertEqual(a[-2:],[f"{P.UP};ADC;2;{v}",f"{P.DOWN};ADC;2;333"])
            self.assertEqual([x for x in a if ";ADC;0;" in x],["0;ADC;0;400"])
        for v in (None,True,617.0,"617",511,768):
            with self.subTest(v=v),self.assertRaisesRegex(ValueError,"B_RANGE"):
                P.bench(v)

    def test_gate_scope_no_aliases(self):
        variants=[]
        for k,v in (("phase_enabled",False),("phase_enabled",1),("rpm_nominal",2100),
                    ("duration_model_cycles",12_000_000),("path","ROM"),("adc_raw10",[400]*8)):
            c=P.bench();c[k]=v;variants.append(c)
        for k,v in (("adc_channel",1),("raw10",618),("cycle",P.DOWN+1)):
            c=P.bench();c["steps"][1][k]=v;variants.append(c)
        c=P.bench();c["steps"].reverse();variants.append(c)
        for c in variants:self.assertIsNone(P.match(c),c)
        with self.assertRaisesRegex(ValueError,"DUPLICATE_JSON_KEY"):
            F.parse(b'{"rpm_nominal":2000,"rpm_nominal":2100}')

    def test_stock_input_no_dynamic_schedule(self):
        c=P.bench()
        for name in ("RPM","P23","MUX","ESP","UART"):
            with self.subTest(name=name),self.assertRaises(ValueError):
                F.render({**c,"steps":[{"cycle":P.UP,"kind":name,"value":20}]})
        c["rpm_nominal"]=0
        _,tape,_=F.render(c)
        self.assertNotIn(b";HSI;",tape)
        self.assertEqual(tape.count(b";P23;"),1)
        c["rpm_nominal"]=2000;c["phase_enabled"]=False
        _,tape,_=F.render(c)
        self.assertGreater(tape.count(b";HSI;"),120)
        self.assertEqual(tape.count(b";P23;"),1)

    def test_rebuild_witness_and_original_rom(self):
        got=P.verify(capture,receipt,rom)
        self.assertEqual(got,witness)
        self.assertEqual(got["status"],"VERIFIED_HOST_ARCHIVE_REOPENED")
        self.assertFalse(got["fresh_run"])
        self.assertEqual([x["high_raw"] for x in got["phases"]],[83,154,83])
        self.assertTrue(all("seq" not in x["first_matching_periodic_snapshot"] for x in got["phases"]))
        with self.assertRaisesRegex(ValueError,"PIN_MISMATCH"):
            P.original_route(wrong_rom)

    def test_receipt_mismatch_stale_identity(self):
        with self.assertRaisesRegex(ValueError,"TRUSTED_EXPORT_SHA"):
            F.verify_bundle(capture,{**receipt,"export_sha256":"0"*64})
        with self.assertRaisesRegex(ValueError,"SOURCE_MANIFEST_REPLAY"):
            F.verify_bundle(capture,{**receipt,"run_id":"run-"+"0"*32})

    def test_negative_wrong_read_epoch_and_PC(self):
        w=witness["phases"][1]
        for old,new in ((";154;0",";83;0"),(";dae4;R;3",";dabb;R;3")):
            f={**files,P.READ:changed(files[P.READ],w["high_read"]["source_line"],old,new)}
            with self.subTest(new=new),self.assertRaisesRegex(ValueError,"HIGH_READ_ROUTE_OR_VALUE"):
                P.prove(f,config,manifest["terminal"],witness["static_route"])

    def test_negative_fabricated_complete_word(self):
        f={**files,P.LIFE:changed(files[P.LIFE],witness["phases"][1]["complete"]["source_line"],";39490;0",";39488;0")}
        with self.assertRaisesRegex(ValueError,"ADC2_COMPLETE_RESULT"):
            P.prove(f,config,manifest["terminal"],witness["static_route"])

    def test_negative_periodic_snapshot_missing_or_relabel(self):
        # Replacing all genuine B snapshots makes the reconstructed 463F phase disappear.
        f={**files,P.SNAP:files[P.SNAP].replace(b";463f;154\n",b";463f;83\n")}
        with self.assertRaisesRegex(ValueError,"ADC2_SNAPSHOT_TRANSITIONS"):
            P.prove(f,config,manifest["terminal"],witness["static_route"])

    def test_window_stale_and_other_profile_gate(self):
        b=P.ProfileBridge.__new__(P.ProfileBridge);b.current=None
        ids={k:receipt[k] for k in F.TOKEN_KEYS}
        query={**ids,"start":2600000,"end":3200000,"series":P.SERIES,"limit":20}
        with self.assertRaisesRegex(ValueError,"NO_ACTIVE_RUN"):b.request("window",query)
        class Live:
            def check(self,given):
                if given!=ids:raise ValueError("STALE_OR_FOREIGN_RUN")
        b.current=Live()
        with self.assertRaisesRegex(ValueError,"ADC2_WINDOW_NOT_QUALIFIED"):b.request("window",query)
        with self.assertRaisesRegex(ValueError,"STALE_OR_FOREIGN_RUN"):
            b.request("window",{**query,"run_id":"run-"+"0"*32})
        with self.assertRaisesRegex(ValueError,"QUERY_FIELDS"):b.request("window",{**query,"address":3})

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("proof",type=Path);cli.add_argument("rom",type=Path);cli.add_argument("wrong_rom",type=Path)
    a=cli.parse_args()
    capture=a.proof/"capture.zip";rom=a.rom;wrong_rom=a.wrong_rom
    receipt=F.parse(F.block(a.proof/"launcher_receipt.json",16384))
    files,manifest=F.read_bundle(capture,receipt);config=F.parse(files["scenario.json"])
    witness=F.parse(F.block(a.proof/"witness.json",65536))
    unittest.main(argv=["test_adc2_profile","-v"])
