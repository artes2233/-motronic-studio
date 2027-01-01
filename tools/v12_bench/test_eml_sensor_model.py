import unittest
from eml_sensor_model import snapshot, Excitation
from dual_bank import Bench, Controls, Mode, fixture_reply
from eml_contract import native_inventory

class ExternalSensorTests(unittest.TestCase):
    def test_m70_nominal_endpoints(self):
        for position,expected in [(0.,(.4,4.6,4.6)),(1.,(4.,1.,1.)),(.5,(2.2,2.8,2.8))]:
            rows=snapshot("M70B50",position,(position,position))
            for row,v in zip(rows,expected):
                self.assertAlmostEqual(row["model_voltage_v"],v)
                self.assertEqual(row["model_excitation_v"],5.)
                self.assertEqual(row["quality"],"MODEL_APPROX_M70_1990_RANGE")
                self.assertIsNone(row["native_voltage_v"])
                self.assertIsNone(row["cpu_address"])
    def test_exact_1994_connector_roles(self):
        rows=snapshot("M70B50",.1,(.2,.8))
        roles={r.name:r for r in native_inventory()}
        self.assertEqual([(r["reference_pin"],r["signal_pin"],r["return_pin"]) for r in rows],
                         [(9,7,2),(12,27,26),(11,28,10)])
        self.assertEqual(roles["main_relay_supply_1"].terminals,(18,))
        self.assertEqual(roles["main_relay_supply_2"].terminals,(36,))
        self.assertEqual(roles["ac_compressor_engaged"].terminals,(41,))
        self.assertEqual(roles["ac_request"].terminals,(44,))
        self.assertEqual(roles["coolant_temperature"].direction,"IN_OUT")
        self.assertEqual(roles["clutch_s70_1994"].terminals,(54,))
        self.assertNotEqual(roles["throttle_power_return_1"].terminals,roles["throttle_sensor_return_1"].terminals)
        self.assertNotEqual(roles["throttle_power_return_2"].terminals,roles["throttle_sensor_return_2"].terminals)
        self.assertTrue(all(r.cpu_address is None and r.value is None for r in roles.values()))
    def test_rail_independence_and_ground_offset(self):
        standard=(Excitation(),Excitation(),Excitation())
        a=snapshot("M70B50",.25,(.2,.8),rails=standard)
        b=snapshot("M70B50",.25,(.2,.8),rails=(standard[0],Excitation(4.,.1),standard[2]))
        self.assertEqual(a[0],b[0])
        self.assertEqual(a[2],b[2])
        self.assertGreater(a[1]["model_voltage_v"],a[2]["model_voltage_v"])
        self.assertAlmostEqual(b[1]["model_voltage_v"],.1+3.9*(4.6-.2*3.6)/5.)
        self.assertAlmostEqual(b[1]["model_excitation_v"],3.9)
    def test_one_missing_excitation_not_borrowed(self):
        for rail in (Excitation(0.,0.),Excitation(float("nan"),0.),Excitation(2.,3.),Excitation(13.8,0.)):
            rows=snapshot("M70B50",.2,(.3,.7),rails=(Excitation(),rail,Excitation()))
            self.assertIsNone(rows[1]["model_voltage_v"])
            self.assertEqual(rows[1]["quality"],"MODEL_EXCITATION_INVALID")
            self.assertEqual(rows[2]["quality"],"MODEL_APPROX_M70_1990_RANGE")
            self.assertEqual(rows[0]["quality"],"MODEL_APPROX_M70_1990_RANGE")
    def test_no_s70_transfer_or_native_output(self):
        for profile,native,reason in [("S70B56",False,"S70_TRANSFER_UNCONFIRMED"),("M70B50",True,"NATIVE_UNAVAILABLE"),("S70B56",True,"NATIVE_UNAVAILABLE")]:
            rows=snapshot(profile,.4,(.3,.6),native_blocked=native)
            for row in rows:
                self.assertEqual(row["quality"],reason)
                self.assertIsNone(row["model_voltage_v"])
                self.assertIsNone(row["native_voltage_v"])
                self.assertIsNone(row["model_excitation_v"])
                self.assertIsNone(row["cpu_address"])
                if native: self.assertIsNone(row["position_fraction"])
    def test_invalid_positions_and_shape_rejected(self):
        for p in (-.1,1.1,float("nan"),True):
            with self.assertRaises(ValueError): snapshot("M70B50",p,(.5,.5))
        with self.assertRaises(ValueError): snapshot("M70B50",.1,(.5,))
        with self.assertRaises(ValueError): snapshot("M70B50",.1,(.5,.5),rails=(Excitation(),))
    def test_bench_entrypoint_separate_model_and_native(self):
        b=Bench("M70B50",Mode.MODEL_ONLY,"model")
        c=Controls(.25,90.,intake_factor=(1.,.7))
        for _ in range(150): f=b.step(.01,c,fixture_reply)
        sensors=f["eml_external_sensor_model"]
        self.assertEqual([r["position_fraction"] for r in sensors],[c.pedal,*[s.throttle_fraction for s in f["sensors"]]])
        self.assertLess(sensors[2]["model_voltage_v"],sensors[1]["model_voltage_v"])
        self.assertTrue(all(r["value"] is None for r in f["eml_connector"]))
        self.assertEqual(f["native_engine"],"NOT_RUN")
        b=Bench("M70B50",Mode.NATIVE_BLOCKED,"native")
        f=b.step(.01,c,lambda _:self.fail("model provider called by native path"))
        self.assertTrue(all(r["quality"]=="NATIVE_UNAVAILABLE" and r["model_voltage_v"] is None and r["native_voltage_v"] is None for r in f["eml_external_sensor_model"]))
        self.assertEqual(f["native_engine"],"NOT_RUN")
    def test_battery_is_not_sensor_reference(self):
        for battery in (8.,13.8,17.):
            b=Bench("M70B50",Mode.MODEL_ONLY,"model")
            f=b.step(.01,Controls(.2,90.,voltage_v=battery),fixture_reply)
            self.assertTrue(all(r["model_excitation_v"]==5. for r in f["eml_external_sensor_model"]))
            self.assertEqual(f["sensors"][0].voltage_v,battery)

if __name__=="__main__": unittest.main()
