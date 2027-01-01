import unittest
from eml_contract import native_inventory
from dual_bank import Bench, Controls, Mode, fixture_reply
class EmlContractTests(unittest.TestCase):
    def test_bank_ti_roles_distinct_and_unmapped(self):
        roles={r.name:r for r in native_inventory()}
        self.assertEqual((roles["injection_signal_1"].bank,roles["injection_signal_1"].terminals),(1,(49,)))
        self.assertEqual((roles["injection_signal_2"].bank,roles["injection_signal_2"].terminals),(2,(50,)))
        self.assertEqual((roles["throttle_feedback_1"].terminals,roles["throttle_feedback_2"].terminals),((27,),(28,)))
        self.assertEqual((roles["throttle_drive_1"].terminals,roles["throttle_drive_2"].terminals),((17,35),(16,34)))
        self.assertTrue(all(r.value is None and r.cpu_address is None for r in roles.values()))
    def test_model_fixture_never_populates_native_signals(self):
        b=Bench("M70B50",Mode.MODEL_ONLY,"fixture")
        for _ in range(80):
            f=b.step(.01,Controls(.23,95.),fixture_reply)
        self.assertEqual(f["engine_state"],"MODEL_TWO_BANK_WORK")
        self.assertEqual(f["eml_balance_basis"],"MODEL_AIRFLOW_PROXY_NOT_FACTORY_TI")
        self.assertTrue(all(r["value"] is None and r["status"]=="DOCUMENTED_ENDPOINT_UNMAPPED" for r in f["eml_connector"]))
        b=Bench("M70B50",Mode.NATIVE_BLOCKED,"native")
        f=b.step(.01,Controls(.23,95.),lambda _:self.fail("fake provider called"))
        self.assertEqual(f["eml_balance_basis"],"UNAVAILABLE")
        self.assertEqual(f["native_engine"],"NOT_RUN")
        self.assertTrue(all(r["value"] is None for r in f["eml_connector"]))
if __name__=="__main__": unittest.main()
