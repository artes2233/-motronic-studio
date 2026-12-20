#!/usr/bin/env python3
"""Actual-source and refusal test suite; no VM or external transport."""
from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import replace
from pathlib import Path
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
import epoch_gate as m

class ArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gate = m.Cpu53Gate.open(CPU53_PATH)
        cls.report = cls.gate.report()
        with zipfile.ZipFile(CPU53_PATH) as z:
            blob = z.read("boot/watch/ram_access.bin")
        # Independent byte-offset oracle: no adapter struct, frame or last-write index.
        cls.raw = raw = []
        for base in range(0, len(blob), 24):
            u = lambda j, n: int.from_bytes(blob[base+j:base+j+n], "little")
            raw.append(dict(cycle=u(0,8),step=u(8,4),pc=u(12,2),addr=u(16,2),
                            size=u(18,1),w=u(21,1),val=u(23,1)))
        cls.writes = w = defaultdict(list)
        seq = []
        for i,e in enumerate(raw):
            if e["w"]:
                w[e["addr"]].append(i)
                if e["size"] == 1 and 0x2F6B <= e["pc"] <= 0x2F95:
                    seq.append(i)
        cls.groups = [seq[i:i+8] for i in range(0,len(seq),8)]
        cls.generation = {i:g for g,rows in enumerate(cls.groups,1) for i in rows}

    def at(self, seq):
        return self.gate.assess(self.gate.request_for(seq))

    def safe(self, out):
        for key in ("permitted_write","current_or_live_state","atomicity_proven","free_sram_proven"):
            self.assertIs(out[key],False,key)

    def test_01_all_3072_loader_boundaries(self):
        self.assertEqual((len(self.groups),len(self.generation)),(384,3072))
        for generation,src in enumerate(self.groups,1):
            for ordinal,seq in enumerate(src):
                out = self.at(seq)
                self.safe(out)
                pending = 7-ordinal
                g = out["group"]
                self.assertEqual((g["epoch"],g["pending_loader_stores"]),(generation,pending))
                self.assertEqual(out["status"],m.INCOMPLETE if pending else m.READY)
                self.assertIs(g["coherent_at_observed_cursor"],pending == 0)
                self.assertEqual(out["cursor"]["sequence"],seq)
                self.assertEqual(out["cursor"]["cycle"],self.raw[seq]["cycle"])
                if pending:
                    self.assertIsNone(g["completed_at"])
                else:
                    self.assertEqual(g["completed_at"],out["cursor"])
                    self.assertEqual({b["origin"]["at"]["sequence"] for b in g["register_bytes"]},set(src))

    def test_02_exact_30_native_reads_independent_source_and_last_writes(self):
        seen, found, passes = Counter(), [], set()
        for generation,src in enumerate(self.groups,1):
            for i in range(src[0]+1,src[-1]):
                a,b = self.raw[i],self.raw[i+1]
                if a["w"] or a["addr"] & 1:
                    continue
                self.assertFalse(b["w"])
                self.assertEqual((a["cycle"],a["step"],a["pc"],a["addr"]+1,a["size"]),
                                 (b["cycle"],b["step"],b["pc"],b["addr"],2))
                sources = [self.writes[x["addr"]][bisect_left(self.writes[x["addr"]],i)-1] for x in (a,b)]
                gens = [self.generation[k] for k in sources]
                relations = "_".join("CURRENT" if k == generation else "PREVIOUS" for k in gens)
                out = self.at(i+1)
                g,word = out["group"],out["read_word"]
                self.safe(out)
                self.assertEqual(out["status"],m.MIXED if gens[0] != gens[1] else m.INCOMPLETE)
                self.assertEqual((g["state"],g["epoch"]),("INCOMPLETE",generation))
                self.assertEqual(g["pending_loader_stores"],sum(p > i for p in src))
                self.assertIs(g["coherent_at_observed_cursor"],False)
                self.assertEqual(word["relation_low_high"],relations)
                self.assertEqual(word["byte_sequences_low_high"],[i,i+1])
                self.assertEqual(word["raw_unsigned_u16"],a["val"] | (b["val"] << 8))
                for o,s,v in zip(word["origins_low_high"],sources,gens):
                    r,pt = self.raw[s],o["at"]
                    self.assertEqual((o["epoch"],pt["sequence"],pt["cycle"],pt["step"],int(pt["pc_hex"],16),
                                      int(o["register_byte_hex"],16),o["raw"]),
                                     (v,s,r["cycle"],r["step"],r["pc"],r["addr"],r["val"]))
                found.append(out)
                seen[relations] += 1
                passes.add(generation)
        self.assertEqual((len(found),len(passes)),(30,12))
        self.assertEqual(seen,{"CURRENT_CURRENT":21,"PREVIOUS_PREVIOUS":4,"PREVIOUS_CURRENT":5})
        self.assertEqual(found,self.report["reads_while_incomplete"])
        self.assertEqual({o["group"]["epoch"] for o in found if o["status"] == m.MIXED},{138,174,182,286,295})

    def test_03_same_word_before_and_after_gate(self):
        probes = [self.at(i) for i in (2362,1741,64966,108881)]
        self.assertEqual([o["status"] for o in probes],[m.MIXED,m.INCOMPLETE,m.INCOMPLETE,m.READY])
        self.assertEqual({o["read_word"]["raw_unsigned_u16"] for o in probes},{0xEBFA})
        self.assertEqual(self.report["counts"]["incomplete_read_statuses"],{m.INCOMPLETE:25,m.MIXED:5})

    def test_04_16_nonloader_word_stores_invalidate(self):
        seqs = [i for i,r in enumerate(self.raw) if r["w"] and r["size"] == 2 and r["addr"] & 1]
        self.assertEqual(len(seqs),16)
        for seq in seqs:
            o = self.at(seq)
            self.safe(o)
            self.assertEqual((o["status"],o["group"]["state"],o["group"]["completed_at"]),
                             (m.UNKNOWN,"INVALIDATED",None))
        self.assertEqual(self.at(23)["reason"],"READ_HAS_UNQUALIFIED_BYTE_ORIGIN")
        self.assertEqual(self.at(77)["status"],m.READY)

    def test_05_mixed_identity_stale_cursor_partial_word_and_phases(self):
        q = self.gate.request_for(2362)
        for key,value in (
            ("run_id","OTHER_RUN"),("profile_id","CFAF"),("archive_sha256","0"*64),("mode","FRESH_VM"),
            ("sequence",2361),("sequence",108882),("sequence",-1),("sequence",True),
            ("cycle",271797),("step",22824),("permitted_write",True)):
            with self.subTest(key=key,value=value):
                out = self.gate.assess(dict(q,**{key:value}))
                self.safe(out)
                self.assertEqual(out["status"],m.UNKNOWN)
        for p in ("DIAGNOSTIC","SHUTDOWN","RESET","REAL_HARDWARE","UNKNOWN"):
            out = self.gate.assess(dict(q,evidence_phase=p))
            self.safe(out)
            self.assertEqual(out["status"],m.UNKNOWN_PHASE)
        self.assertIs(self.at(7)["current_or_live_state"],False)

    def test_06_exact_archive_pin_and_factory_required(self):
        stock = CPU53_PATH.read_bytes()
        self.assertEqual(hashlib.sha256(stock).hexdigest(),m.ARCHIVE_SHA)
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory)/"lookalike.zip"
            i = len(stock)//2
            p.write_bytes(stock[:i]+bytes([stock[i]^1])+stock[i+1:])
            with self.assertRaisesRegex(m.EvidenceError,"^SOURCE_ARCHIVE_PIN_MISMATCH$"):
                m.Cpu53Gate.open(p)
        with self.assertRaisesRegex(m.EvidenceError,"^USE_PINNED_ARCHIVE_FACTORY$"):
            m.Cpu53Gate({})

    def test_07_actual_cli_mixed_result_and_dupe_key_refusal(self):
        cmd = [sys.executable,"-B",str(Path(__file__).with_name("epoch_gate.py").resolve()),"--cpu53",str(CPU53_PATH)]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"query.json"
            good = json.dumps(self.gate.request_for(2362))
            for body,code,field,value in (
                (good,3,"status",m.MIXED),
                (good[:-1]+', "sequence": 7}',2,"reason","DUPLICATE_QUERY_KEY")):
                p.write_text(body,encoding="utf-8")
                r = subprocess.run([*cmd,"--query",str(p)],capture_output=True,text=True)
                self.assertEqual(r.returncode,code,r.stderr)
                self.assertEqual(json.loads(r.stdout)[field],value)

class SyntheticNegativeTests(unittest.TestCase):
    """Internal synthetic observations, never publishable as CPU53."""
    D = m._Domain("SYNTHETIC_TEST_ONLY","synthetic-test","not-vehicle","0"*64,"SYNTHETIC_TEST_SCOPE")
    DEFAULT = (0,0xEA,0xFE,0xEA,0xFA,0xEB,0xCE,0xF8)

    def fresh(self):
        return m._Replay(self.D,self.DEFAULT)
    def event(self,r,pc,addr,write=1,width=1,seq=None,cycle=None,**changes):
        s = r.expected_seq if seq is None else seq
        c = r.last_cycle+7 if cycle is None else cycle
        v = r.state.raw[addr-0x68]
        return replace(m._Byte(s,c,r.last_step+1,pc,addr,addr,width,2,255,write,v,v),**changes)
    def loader(self,r,lo=0,hi=8):
        for pc,addr in m.LOADER[lo:hi]:
            r.add((self.event(r,pc,addr),),self.D)
    def read(self,r,addr):
        low = self.event(r,0x9999,addr,write=0,width=2)
        high = self.event(r,0x9999,addr+1,write=0,width=2,seq=low.seq+1)
        r.add((low,high),self.D)
        out = m._describe(self.D,r.frames[high.seq])
        self.assertIs(out["permitted_write"],False)
        self.assertEqual(out["source"]["mode"],"SYNTHETIC_TEST_ONLY")
        return out

    def test_08_equal_raw_mixed_origins_and_group_wait(self):
        r = self.fresh()
        self.loader(r)
        self.loader(r,0,5)
        cases = []
        for a in (0x68,0x6C,0x6E):
            out = self.read(r,a)
            cases.append((out["read_word"]["relation_low_high"],out["status"]))
            self.assertEqual(out["group"]["pending_loader_stores"],3)
            self.assertEqual(tuple(p["raw"] for p in out["group"]["register_bytes"]),self.DEFAULT)
        self.assertEqual(cases,[("CURRENT_CURRENT",m.INCOMPLETE),("PREVIOUS_CURRENT",m.MIXED),
                                ("PREVIOUS_PREVIOUS",m.INCOMPLETE)])
        self.loader(r,5,8)
        self.assertEqual(self.read(r,0x6C)["status"],m.READY)

    def test_09_unknown_byte_witness_even_with_agreeing_raw(self):
        r = self.fresh()
        self.loader(r,0,1)
        out = self.read(r,0x68)
        self.assertEqual(out["read_word"]["raw_unsigned_u16"],0xEA00)
        self.assertEqual(out["read_word"]["relation_low_high"],"UNQUALIFIED_CURRENT")
        self.assertEqual((out["status"],out["reason"],out["group"]["state"]),
                         (m.UNKNOWN,"READ_HAS_UNQUALIFIED_BYTE_ORIGIN","INCOMPLETE"))

    def test_10_stale_reused_record_latches_gap(self):
        r = self.fresh()
        e = self.event(r,0x2F6B,0x69)
        r.add((e,),self.D)
        with self.assertRaisesRegex(m.EvidenceError,"^STALE_OR_MISSING_RECORD$"):
            r.add((e,),self.D)
        with self.assertRaisesRegex(m.EvidenceError,"^LATCHED_EVIDENCE_GAP$"):
            self.loader(r,1,2)

    def test_11_missing_or_reordered_store_cannot_seal(self):
        r = self.fresh()
        self.loader(r,0,1)
        with self.assertRaisesRegex(m.EvidenceError,"^INCOMPLETE_REORDERED_REFRESH$"):
            self.loader(r,2,3)
        with self.assertRaisesRegex(m.EvidenceError,"^LATCHED_EVIDENCE_GAP$"):
            r.seal(self.DEFAULT,1)

    def test_12_unknown_phase_no_carried_ready(self):
        for phase in ("SYNTHETIC_RESET","SYNTHETIC_SHUTDOWN","SYNTHETIC_DIAG","UNPROVEN"):
            r = self.fresh()
            self.loader(r)
            self.assertEqual(self.read(r,0x68)["status"],m.READY)
            with self.assertRaisesRegex(m.EvidenceError,"^UNTRUSTED_PHASE_TRANSITION$"):
                r.add((self.event(r,0x2F6B,0x69),),replace(self.D,evidence_phase=phase))
            with self.assertRaisesRegex(m.EvidenceError,"^LATCHED_EVIDENCE_GAP$"):
                r.seal(self.DEFAULT,r.expected_seq)

    def test_13_same_value_nonloader_store_invalidates(self):
        r = self.fresh()
        self.loader(r)
        self.assertEqual(self.read(r,0x68)["status"],m.READY)
        e = self.event(r,0x5555,0x68)
        self.assertEqual(e.raw,e.old)
        r.add((e,),self.D)
        out = self.read(r,0x68)
        self.assertEqual((out["status"],out["group"]["state"]),(m.UNKNOWN,"INVALIDATED"))
        self.loader(r)
        self.assertEqual(self.read(r,0x68)["status"],m.READY)

    def test_14_truncated_final_epoch_same_raw_not_sealable(self):
        r = self.fresh()
        self.loader(r)
        self.loader(r,0,7)
        with self.assertRaisesRegex(m.EvidenceError,"^UNFINISHED_AT_WATCH_END$"):
            r.seal(self.DEFAULT,r.expected_seq)

    def test_15_crossrun_old_cycle_bad_hook_alias_and_unknown_old(self):
        for changes,domain,reason in (
            ({},replace(self.D,run_id="wrong-run"),"MIXED_RUN_PROFILE_OR_SOURCE"),
            ({"cycle":0},self.D,"STALE_OR_OUTSIDE_WATCH_CURSOR"),
            ({"hook_phase":1},self.D,"UNTRUSTED_CPU_HOOK_PHASE"),
            ({"requested":0x68},self.D,"RF_ADDRESS_OR_ALIAS_UNPROVEN"),
            ({"old":0x55},self.D,"OBSERVED_OLD_VALUE_MISMATCH")):
            r = self.fresh()
            self.loader(r)
            with self.subTest(reason=reason):
                with self.assertRaisesRegex(m.EvidenceError,"^"+reason+"$"):
                    r.add((self.event(r,0x2F6B,0x69,**changes),),domain)

    def test_16_partial_word_or_missing_raw_record(self):
        r = self.fresh()
        with self.assertRaisesRegex(m.EvidenceError,"^PARTIAL_OPERATION$"):
            r.add((self.event(r,0x9999,0x68,write=0,width=2),),self.D)
        r = self.fresh()
        with self.assertRaisesRegex(m.EvidenceError,"^STALE_OR_MISSING_RECORD$"):
            r.add((self.event(r,0x2F6B,0x69,seq=1),),self.D)

if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--cpu53",required=True,type=Path)
    CPU53_PATH = cli.parse_args().cpu53.resolve()
    print("CPU53 exact archive SHA:",m.ARCHIVE_SHA,flush=True)
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    if not result.wasSuccessful():
        sys.exit(1)
