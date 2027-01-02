#!/usr/bin/env python3
"""Exercise ordinary detached V12 model with one shared crank timebase.

JSON lines are MODEL_ONLY, never an ECU capture. No I/O to hardware.
"""
import argparse
import json
from dual_bank import Bench, Controls, Mode, fixture_reply


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id",required=True)
    parser.add_argument("--bank1-phase",type=float,required=True)
    parser.add_argument("--bank2-phase",type=float,required=True)
    args=parser.parse_args()
    b=Bench("M70B50",Mode.MODEL_ONLY,args.run_id,
            wheel_phase_deg=(args.bank1_phase,args.bank2_phase))
    # 0.6s starter, 0.7s both banks, 0.4s isolated pickup dropout (model
    # observability only), 0.4s recovery, 0.7s brake and model fuel off.
    for i in range(280):
        braking=i>=210
        enabled=(True,not 130<=i<170)
        control=Controls(pedal=.23 if not braking else 0.,
                         starter_nm=95. if i<60 else 0.,
                         brake_nm=450. if braking else 15.,
                         crank_pickup_available=enabled)
        frame=b.step(.01,control,None if braking else fixture_reply)
        print(json.dumps(frame["crank_reference_model"],allow_nan=False))
    b.close()

if __name__=="__main__":
    main()
