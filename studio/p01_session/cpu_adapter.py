"""CPU boundary for a single model timebase. No guest or wall/model clock conversion."""
from dataclasses import dataclass
from math import isfinite

STEP = 2_000_000
HZ = 8_000_000
TTL_NS = 1_250_000_000
SCOPE = 'HOST_PLANT_MODEL_ONLY'
CLOCK = 'R3_PLANT_MODEL_TICKS'
KEYS = {'engine_rpm_model','intake_air_model_c','intake_mux0_raw10','coolant_model_c',
        'coolant_mux1_raw10','throttle_adc2_raw10','running_model'}

def check(ok, code):
    if not ok:
        raise ValueError(code)

def integer(v):
    return type(v) is int and v >= 0

@dataclass(frozen=True)
class Expected:
    run: str
    rev: int
    start: int
    load: int
    air: int
    command: dict | None

def validate(e, row, now):
    check(type(row) is dict and row.get('run_id') == e.run and
          row.get('source') == SCOPE and row.get('native_ecu') is False, 'FOREIGN_SOURCE')
    for key in ('slot','model_input_tick','model_sample_tick','model_tick_hz',
                'input_rev','observed_monotonic_ns'):
        check(integer(row.get(key)), 'INVALID_COORDINATE')
    check(row['model_tick_hz'] == HZ and row['input_rev'] == e.rev and
          row['model_input_tick'] == e.start == row['slot'] * STEP and
          row['model_sample_tick'] == e.start + STEP, 'NOT_EXACT_NEXT_SLOT')
    obs = row['observed_monotonic_ns']
    check(integer(now) and 0 <= now-obs <= TTL_NS, 'NO_FRESH')
    c = row.get('controls')
    check(type(c) is dict and type(c.get('load_pct')) is int and
          type(c.get('air_c')) is int and type(c.get('throttle_pct')) is int and
          c == dict(load_pct=e.load, air_c=e.air, throttle_pct=0, starter_on=False, ignition_on=True)
          and c['starter_on'] is False and c['ignition_on'] is True, 'CONTROLS_MISMATCH')
    r = row.get('readings')
    check(type(r) is dict and set(r) == KEYS and type(r['running_model']) is bool,
          'INCOMPLETE_SAMPLE')
    for k in KEYS - {'running_model'}:
        v = r[k]
        check(type(v) in (float,int) and isfinite(v), 'NON_NUMERIC_READING')
        if k.endswith('raw10'):
            check(integer(v) and v <= 1023, 'RAW10_RANGE')
    check(r['intake_air_model_c'] == e.air, 'AIR_NOT_APPLIED')
    check('last_apply' in row, 'MISSING_RECEIPT')
    a = row['last_apply']
    if e.rev == 0:
        check(e.command is None and a is None and e.start == 0, 'BAD_BASELINE')
    else:
        q = e.command
        check(type(a) is dict and type(q) is dict and q.get('run_id') == e.run and
              q.get('sequence') == e.rev and q.get('apply_model_tick') == e.start and
              q.get('field') in ('load_pct','air_c') and
              q.get('value') == c[q['field']], 'UNBOUND_RECEIPT')
        for key in ('run_id','sequence','field','value','apply_model_tick','accepted_monotonic_ns'):
            check(key in q and type(a.get(key)) is type(q[key]) and a[key] == q[key],
                  'RECEIPT_MISMATCH')
        check(integer(a.get('applied_monotonic_ns')) and integer(a['accepted_monotonic_ns']) and
              a['accepted_monotonic_ns'] <= a['applied_monotonic_ns'] <= obs, 'TIME_ORDER')
    return now-obs
