"""Run existing strict 352 CPU probes; verify the native/mechanical boundary."""
import argparse
import hashlib
import json
import pathlib
import subprocess
from dual_bank import Bench, Controls, Mode

ROM_SHA="e439262406b3764b6643ce2406c563f9edc75fe97098dbf89c9ada8309a0b2b1"
MASK_SHA="7091b4dea15a6c35b52609a3ac5db0f4f8196629f0bd2cd388b112c7e2396e62"
def verify(path, size, sha):
    data=pathlib.Path(path).read_bytes()
    if len(data)!=size or hashlib.sha256(data).hexdigest()!=sha:
        raise ValueError("unexpected archive identity")
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--probe",required=True)
    p.add_argument("--rom",required=True)
    p.add_argument("--mask",required=True)
    a=p.parse_args()
    verify(a.rom,32768,ROM_SHA)
    verify(a.mask,8192,MASK_SHA)
    expected=[
        "CPU_1 stop=EXTERNAL_INPUT_UNAVAILABLE instructions=2372 cycles=3768 output_attempts=13 rom=UNCHANGED engine=NOT_RUN",
        "CPU_2 stop=EXTERNAL_INPUT_UNAVAILABLE instructions=2372 cycles=3768 output_attempts=13 rom=UNCHANGED engine=NOT_RUN",
        "PASS two independent bounded CPU sessions; EML=NOT_MODELED; physical=NOT_RUN",
    ]
    # The probe has no provider of unknown hardware responses; simply report
    # bounded execution. Instances use the same archive, not paired vehicle dumps.
    completed=subprocess.run([a.probe,a.rom,a.mask],check=True,text=True,capture_output=True,timeout=20)
    lines=completed.stdout.splitlines()
    if lines!=expected:
        raise RuntimeError("unexpected original probe outcome")
    verify(a.rom,32768,ROM_SHA)
    verify(a.mask,8192,MASK_SHA)
    b=Bench("M70B50",Mode.NATIVE_BLOCKED,"native-352-boundary")
    def forbidden(_):
        raise AssertionError("model fixture called by native boundary")
    # Mechanical motoring is deliberately separate; no reported ECU outputs
    # feed the model. This verifies that no bank can receive invented work.
    for _ in range(40): frame=b.step(.01,Controls(pedal=.3,starter_nm=100.),forbidden)
    assert frame["native_engine"]=="NOT_RUN"
    assert frame["engine_state"]=="NATIVE_ENGINE_NOT_RUN"
    assert frame["eml_status"]=="UNAVAILABLE"
    assert frame["rpm"]>0 and all(x["torque_nm"]==0 and x["source"]=="UNAVAILABLE" for x in frame["banks"])
    assert all(x["fuel_kg"] is None and x["spark"] is None for x in frame["cylinder_outputs"])
    assert frame["model_phase_references"]==[]
    for _ in range(350): frame=b.step(.01,Controls(),forbidden)
    assert frame["rpm"]==0 and frame["native_engine"]=="NOT_RUN"
    print(json.dumps({
        "file_identity":"EXACT_ARCHIVE_352_6566",
        "rom_sha256":ROM_SHA,"mask_sha256":MASK_SHA,
        "cpu_instances":"TWO_INDEPENDENT_SAME_ARCHIVE_NOT_VEHICLE_PAIR",
        "cpu_results":["EXTERNAL_INPUT_UNAVAILABLE","EXTERNAL_INPUT_UNAVAILABLE"],
        "instructions_per_cpu":2372,"machine_cycles_per_cpu":3768,
        "output_attempts_per_cpu":13,"native_coupling":"BLOCKED",
        "native_engine":"NOT_RUN","physical":"NOT_RUN",
        "reason":"unconfirmed exact 352 board/ASIC input mapping and actual EML provider",
        "mechanical_model_boundary":"PASS",
        "bank_outputs":["UNAVAILABLE","UNAVAILABLE"],
    },sort_keys=True))
if __name__=="__main__": main()
