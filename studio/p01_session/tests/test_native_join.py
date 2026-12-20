"""Run from any directory: python3 -I -B <path>/test_native_join.py."""
from pathlib import Path
import json
import sys
import threading
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from native_join import PROFILE, JOBS, inspect_finished_slot
from serve import Server, API
from studio_client import LocalStudio, NativeProfileBlocked


def example(channel='IAT'):
    job, mux, enc = JOBS[channel]
    return dict(job=job, applied_input_name=mux, raw_encoding=enc, slot=2,
                input_apply_tick=23_700_000, request_tick=24_000_000, response_tick=24_010_000,
                raw=33 if channel=='RPM' else 900,
                payload_hex='2100' if channel=='RPM' else '0384')


class Slots(unittest.TestCase):
    def test_valid_records_all_channels_never_live(self):
        for ch in JOBS:
            with self.subTest(ch=ch):
                self.assertEqual(inspect_finished_slot(ch,example(ch)),('FINISHED_ROW_NOT_LIVE',))

    def test_temperature_alias_is_not_a_valid_channel(self):
        for change in (dict(job=JOBS['ECT'][0]),dict(applied_input_name='MUX1'),dict(raw_encoding='RAW8')):
            with self.subTest(change=change):
                self.assertIn('NAMED_CHANNEL_MISMATCH',inspect_finished_slot('IAT',example()|change))

    def test_model_and_prepared_only_not_observations(self):
        for r in (dict(source='HOST_PLANT_MODEL_ONLY'),
                  dict(example(),input_apply_tick=None,scheduled_model_input_tick=23_700_000)):
            self.assertIn('NO_ACTUAL_APPLICATION_OR_REQUEST_WINDOW',inspect_finished_slot('IAT',r))

    def test_scheduled_is_not_applied_and_reply_must_be_in_this_slot(self):
        for change in (dict(input_apply_tick=24_000_000),dict(input_apply_tick=23_679_999),
                       dict(response_tick=24_000_000),dict(response_tick=25_680_000),
                       dict(slot=3),dict(request_tick=24_000_001)):
            with self.subTest(change=change):
                self.assertIn('OUTSIDE_APPLIED_SLOT_WINDOW',inspect_finished_slot('IAT',example()|change))
        self.assertEqual(inspect_finished_slot('IAT',example()|dict(input_apply_tick=23_680_000,
                                                    response_tick=25_679_999)),('FINISHED_ROW_NOT_LIVE',))

    def test_incomplete_or_wrong_raw(self):
        for change, why in [(dict(payload_hex='03'),'INCOMPLETE_PAYLOAD'),
                            (dict(raw=901),'RAW_MISMATCH'),(dict(payload_hex='0400',raw=1024),'RAW_MISMATCH')]:
            self.assertIn(why,inspect_finished_slot('ECT',example('ECT')|change))

    def test_missing_mux_none_for_rpm_is_not_a_proof(self):
        r=example('RPM')
        del r['applied_input_name']
        self.assertIn('NAMED_CHANNEL_MISMATCH',inspect_finished_slot('RPM',r))


class StudioEndpoint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=Server(('127.0.0.1',0),API)
        cls.thread=threading.Thread(target=cls.server.serve_forever,kwargs={'poll_interval':.02})
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def setUp(self):
        self.client=LocalStudio({'origin':self.server.origin,'key':self.server.key})

    def test_native_aliases_report_gap_without_fallback(self):
        with patch('controller.P02Plant',side_effect=AssertionError('MODEL_FALLBACK')):
            for p in ('native',PROFILE):
                with self.assertRaises(NativeProfileBlocked) as e:
                    self.client.request('open',{'profile':p})
                self.assertEqual(str(e.exception),'BLOCKED_NATIVE_PROFILE')
                r=e.exception.report
                self.assertEqual(r['reason'],'0E1_FIXED_LOAD_0_AIR_20')
                self.assertEqual(r['join']['controls'],{'load_pct':{'native_p01_fixed':0},'air_c':{'native_p01_fixed':20}})
                self.assertFalse(r['fresh'])
                self.assertFalse(r['native_started'])
                self.assertIsNone(r['sample'])
                self.assertIsNone(r['run_id'])
                self.assertIsNone(self.server.studio.device)
                self.assertIsNone(self.client.sample)

    def test_native_cannot_be_opened_with_caller_run_receipt_or_file_row(self):
        for k,v in [('run_id','foreign'),('receipt',{'applied':True}),('sample',example())]:
            with self.assertRaisesRegex(RuntimeError,'PROFILE_REQUIRED'):
                self.client.request('open',{'profile':'native',k:v})
        self.assertIsNone(self.server.studio.device)

    def test_failed_native_attempt_does_not_change_an_open_model(self):
        try:
            baseline=self.client.open_model()
            run=self.client.run
            self.assertTrue(baseline['fresh'])
            self.assertIsNotNone(self.client.sample)
            with self.assertRaises(NativeProfileBlocked):
                self.client.request('open',{'profile':'native'})
            self.assertIsNone(self.client.sample)
            self.assertEqual(self.server.studio.run,run)
            self.assertIsNotNone(self.server.studio.device)
            self.assertFalse(self.client.request('state',{'run_id':run})['native_ecu'])
        finally:
            if self.client.run:
                self.client.close()

if __name__=='__main__':
    unittest.main(verbosity=2)
