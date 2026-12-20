CREATE TABLE sources(id INTEGER PRIMARY KEY,name TEXT UNIQUE,sha256 TEXT,content BLOB);

CREATE TABLE firmware(id INTEGER PRIMARY KEY,source_id INTEGER REFERENCES sources,role TEXT,base INTEGER,size INTEGER,code_sum INTEGER,stored_code_sum INTEGER);

CREATE TABLE maps(id INTEGER PRIMARY KEY,source_id INTEGER REFERENCES sources,name TEXT,header_file INTEGER,body_file INTEGER,nx INTEGER,ny INTEGER,axes TEXT,descriptors TEXT,sites TEXT,category TEXT,related TEXT,status TEXT);

CREATE TABLE map_bytes(map_id INTEGER REFERENCES maps,firmware_id INTEGER REFERENCES firmware,header BLOB,body BLOB,PRIMARY KEY(map_id,firmware_id));

CREATE TABLE ram(id INTEGER PRIMARY KEY,source_id INTEGER REFERENCES sources,address_text TEXT,description TEXT,size_text TEXT,formula TEXT,status TEXT);

CREATE TABLE functions(id INTEGER PRIMARY KEY,address INTEGER,name TEXT,description TEXT,status TEXT,source_id INTEGER REFERENCES sources);

CREATE TABLE findings(id INTEGER PRIMARY KEY,topic TEXT,description TEXT,status TEXT,source_id INTEGER REFERENCES sources);

CREATE TABLE test_results(id INTEGER PRIMARY KEY,source_id INTEGER REFERENCES sources,suite TEXT,row_json TEXT);

CREATE TABLE map_tests(descriptor INTEGER PRIMARY KEY,table_cpu INTEGER,nx INTEGER,ny INTEGER,cases INTEGER,mismatch INTEGER,original_changed INTEGER,relocated_changed INTEGER,errors INTEGER,source_id INTEGER REFERENCES sources);

CREATE TABLE code_diffs(id INTEGER PRIMARY KEY,baseline_id INTEGER REFERENCES firmware,patched_id INTEGER REFERENCES firmware,file_offset INTEGER,cpu_address INTEGER,baseline_bytes BLOB,patched_bytes BLOB);

CREATE VIEW map_overview AS SELECT m.*,printf('0x%04X',header_file+32768) AS header_cpu,printf('0x%04X',body_file+32768) AS body_cpu FROM maps m;

CREATE TABLE instructions(address INTEGER PRIMARY KEY,next_address INTEGER,bytes BLOB,assembly TEXT,flow TEXT,region TEXT);

CREATE TABLE cfg_edges(source INTEGER,target INTEGER,kind TEXT);

CREATE TABLE cfg_blocks(start INTEGER PRIMARY KEY,end_exclusive INTEGER,label TEXT);

CREATE TABLE cfg_roots(address INTEGER,kind TEXT,label TEXT);

CREATE TABLE memory_refs(instruction INTEGER,address INTEGER,operand TEXT,region TEXT,access TEXT,FOREIGN KEY(instruction) REFERENCES instructions(address));

CREATE TABLE call_sites(site INTEGER,target INTEGER);

CREATE TABLE analysis_meta(key TEXT PRIMARY KEY,value TEXT);

CREATE TABLE external_notes (archive text,path text,sha256 text,body text,scope text,status text default "unverified",primary key(archive,path));

CREATE TABLE note_review (archive text,path text,line integer,excerpt text,status text default "unverified");

CREATE TABLE master_reference (version text primary key,sha256 text,body text);

CREATE TABLE document_audit(path text primary key, sha256 text, lines integer, status text, summary text);

CREATE TABLE audited_claims(id integer primary key, source_path text, claim text, status text, evidence text);

CREATE TABLE decoder_audit_v13(address integer, old_bytes text, old_assembly text, reference_mnemonic text, reference_length integer);

CREATE TABLE decoder_audit_v14(address integer, old_length integer, new_length integer, old_assembly text, new_assembly text, reference_mnemonic text);

CREATE TABLE cfg_candidate_v14(address integer primary key,length integer,bytes blob,assembly text);

CREATE TABLE cfg_candidate_edges_v14(source integer,target integer,kind text);

CREATE TABLE indirect_v15(source integer,target integer,status text);

CREATE TABLE cfg_added_v15(address integer primary key,length integer,assembly text);

CREATE TABLE cfg_added_edges_v15(source integer,target integer,kind text);

CREATE TABLE cfg_added_v17(address integer primary key,length integer,assembly text);

CREATE TABLE cfg_edges_v17(source integer,target integer,kind text);

CREATE TABLE vm45_evidence (name text primary key, evidence text);

CREATE TABLE vm48_audit (topic text, evidence text, status text);

CREATE TABLE emulator_audit_notes(version integer primary key, evidence text);

CREATE TABLE vm50_audit (topic text, evidence text);

CREATE TABLE vm51_audit (topic text, evidence text);

CREATE TABLE vm52_audit (topic text, evidence text, status text);

CREATE TABLE vm53_audit (topic text, evidence text);

CREATE TABLE vm54_audit (item text primary key, evidence text);

CREATE TABLE vm56_runs(name primary key, data_json);

CREATE TABLE vm56_audit(topic primary key,level,source,observation,limitations);

CREATE TABLE vm56_opcodes(op primary key,handler,level);

CREATE TABLE vm56_sources(path primary key,sha256,size);

CREATE TABLE vm56_logs(path primary key,content);

CREATE TABLE vm57_runs(name primary key,summary,exchange,scenario_sha256);

CREATE TABLE vm57_files(path primary key,sha256,content);

CREATE TABLE vm58_runs(scenario primary key,summary,exchange,baseline);

CREATE TABLE vm59_runs(name primary key,summary,diagnostics);

CREATE TABLE vm59_notes(content);

CREATE TABLE integration_kb01(branch text, claim text, status text, evidence text, limitations text);

CREATE TABLE integration_hashes_kb01(branch text,path text,expected text,actual text);

CREATE TABLE firmware_policy_kb02(firmware_id INTEGER PRIMARY KEY REFERENCES firmware, purpose TEXT, calibration_reference INTEGER, motor_test_reference INTEGER, note TEXT);

CREATE TABLE catalog_pointer_kb02(firmware_id INTEGER,map_id INTEGER,descriptor INTEGER,descriptor_word INTEGER,rw6e INTEGER,slot INTEGER,actual_header INTEGER,catalog_header INTEGER,delta INTEGER,vm_match INTEGER,status TEXT,PRIMARY KEY(firmware_id,map_id,descriptor));

CREATE TABLE integration_kb02(branch TEXT,claim TEXT,status TEXT,evidence TEXT,limitations TEXT);

CREATE VIEW reference_map_bytes_kb02 AS SELECT mb.* FROM map_bytes mb JOIN firmware_policy_kb02 fp USING(firmware_id) WHERE fp.calibration_reference=1;

CREATE TABLE kb03_provenance(path text,sha256 text,role text);

CREATE TABLE kb03_regression(id text primary key,status text,details text);

CREATE TABLE kb04_ram_byte_evidence(address text, read_pc text, read_claim text, read_actual text, read_status text, write_pc text, write_claim text, write_actual text, write_status text);

CREATE TABLE kb04_candidate_regression(id text primary key,status text,evidence_json text);

CREATE TABLE kb04_provenance(name text primary key,sha256 text);

CREATE TABLE kb04_candidate_notes(topic text primary key, detail text);

CREATE TABLE kb05_document_registry(archive text,path text,sha256 text,lines integer,duplicate_of text,review_status text,primary key(archive,path));

CREATE TABLE kb05_dot03_byte_evidence(pc text primary key,claimed text,actual text,match integer,source_sha256 text);

CREATE TABLE kb05_adc_ring(descriptor_pc integer primary key,descriptor integer,destination integer,next_pointer integer,status text);

CREATE TABLE kb05_provenance(name text primary key,sha256 text);

CREATE TABLE kb06_maf_byte_evidence(pc text, claim text, actual text, matched integer);

CREATE TABLE kb06_maf_table(adc integer primary key, raw integer);

CREATE TABLE kb06_maf_edges(fault integer, count integer, sum integer, pc text, ram457c integer, r8c integer, psw text, scope text);

CREATE TABLE kb06_provenance(name text, sha256 text);

CREATE TABLE kb07_kw71_bytes(pc text primary key, expected text, actual text, matched integer);

CREATE TABLE kb07_kw71_tests(test text primary key, cases integer, status text, scope text);

CREATE TABLE kb07_provenance(name text,sha256 text);

CREATE TABLE kb08_divu_evidence(id text primary key, source text, locator text, finding text, limitation text);

CREATE TABLE kb08_provenance(name text, sha256 text);

CREATE TABLE kb09_irq04(offset_clocks integer primary key, first_pc text, end_clock integer, pending text, next_pc text, evidence text);

CREATE TABLE kb09_provenance(path text primary key, sha256 text);

CREATE TABLE kb10_evidence(id text primary key, scope text, cases integer, status text, limitation text, archive_sha256 text);

CREATE TABLE kb10_temperature_lut(adc_raw integer primary key,iat_d0 integer,ect_d4 integer);

CREATE TABLE kb10_logs(source text primary key, log text);

CREATE TABLE kb11_sram_ranges(start integer,end_inclusive integer,pattern text,scope text);

CREATE TABLE kb11_provenance(name text,sha256 text);

CREATE TABLE kb12_online_candidate(address integer primary key, scope text not null);

CREATE TABLE kb12_provenance(name text primary key, sha256 text, scope text);

CREATE TABLE kb15_provenance(artifact TEXT PRIMARY KEY,sha256 TEXT NOT NULL,validation TEXT NOT NULL);

CREATE TABLE kb15_members(artifact TEXT REFERENCES kb15_provenance,member TEXT,sha256 TEXT,content BLOB,PRIMARY KEY(artifact,member));

CREATE TABLE kb15_evidence(artifact TEXT REFERENCES kb15_provenance,source_id INTEGER REFERENCES sources,pc TEXT,claim TEXT,scope TEXT,PRIMARY KEY(artifact,source_id,pc));

CREATE TABLE kb15_ledger(sha256 TEXT PRIMARY KEY,status TEXT,record_json TEXT);

CREATE TABLE kb31_catalog_reconciliation(map_id INTEGER PRIMARY KEY REFERENCES maps(id),header_cpu INTEGER NOT NULL,body_cpu INTEGER NOT NULL,record_kind TEXT NOT NULL,structural_status TEXT NOT NULL,semantic_status TEXT NOT NULL,evidence_json TEXT NOT NULL);

CREATE TABLE kb33_trace_files(
 trace_file_id INTEGER PRIMARY KEY,
 source_id INTEGER NOT NULL REFERENCES sources(id),
 artifact TEXT NOT NULL,
 member TEXT NOT NULL,
 member_sha256 TEXT NOT NULL,
 dataset TEXT NOT NULL,
 rom TEXT NOT NULL,
 scenario TEXT NOT NULL,
 provenance TEXT NOT NULL CHECK(provenance='IMPORTED_ARCHIVED_EVIDENCE_NOT_NEW_EXECUTION'),
 UNIQUE(artifact,member),
 FOREIGN KEY(artifact,member) REFERENCES kb15_members(artifact,member)
);

CREATE TABLE kb33_trace_rows(
 trace_file_id INTEGER NOT NULL REFERENCES kb33_trace_files(trace_file_id),
 row_ordinal INTEGER NOT NULL CHECK(row_ordinal>0),
 record_sha256 BLOB NOT NULL CHECK(length(record_sha256)=32),
 cycle INTEGER,
 pc INTEGER,
 executed_pc INTEGER,
 kind TEXT,
 input1 INTEGER,
 input2 INTEGER,
 actual INTEGER,
 payload TEXT NOT NULL,
 PRIMARY KEY(trace_file_id,record_sha256),
 UNIQUE(trace_file_id,row_ordinal)
) WITHOUT ROWID;

CREATE INDEX kb33_trace_files_dataset_rom_scenario ON kb33_trace_files(dataset,rom,scenario);

CREATE INDEX kb33_trace_rows_pc_cycle ON kb33_trace_rows(trace_file_id,pc,cycle) WHERE pc IS NOT NULL;

CREATE INDEX kb33_trace_rows_file_cycle ON kb33_trace_rows(trace_file_id,cycle) WHERE cycle IS NOT NULL;

CREATE INDEX kb33_trace_rows_kind_inputs ON kb33_trace_rows(trace_file_id,kind,input1,input2) WHERE kind IS NOT NULL;
