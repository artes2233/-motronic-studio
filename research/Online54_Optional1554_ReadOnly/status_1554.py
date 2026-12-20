"""Optional native-backed normal DME31 policy extension. Host-only."""
from types import MappingProxyType
from normal_profile import NormalDME31, decode_payload
from dme31 import Query, Value

STATUS_QUERIES = MappingProxyType({
    'road_count_0842': Query(1, 0x0842, 2, 0xfe),
    'flag_byte_00b6': Query(1, 0x00b6, 1, 0xfe),
    'flag_byte_009e': Query(1, 0x009e, 1, 0xfe),
    'flag_byte_08cf': Query(1, 0x08cf, 1, 0xfe),
})
FLAG_OLD = dict(zip(('flag_byte_00b6','flag_byte_009e','flag_byte_08cf'), ('flags_b6_candidate','flags_9e_candidate','flags_8cf_candidate')))

def decode_status(key, payload):
    p = bytes(payload)
    q = STATUS_QUERIES[key]
    if len(p) != q.size:
        raise ValueError('status payload length')
    quality = ['ARCHIVED_NATIVE_WIRE_AND_READ_PC','UNVALIDATED_ON_PHYSICAL_ECU']
    if key == 'road_count_0842':
        vals = {
            'speed_count':Value(p[0],'count','stock RAM 4642; native VM modeled EXTINT accumulation/publication'),
            'adc6_norm_neighbor':Value(p[1],'count','stock RAM 4643; unrelated normalized ADC6 byte'),
        }
        quality += ['PUBLICATION_PERIOD_NOT_WIRE_SAMPLE_AGE','NO_PHYSICAL_SPEED_CONVERSION']
    else:
        vals = dict(decode_payload(FLAG_OLD[key],p).values)
        quality += ['NON_ATOMIC_ACROSS_ADDRESSES','AUTHORED_BIT_LABELS_NOT_PHYSICAL_PINS']
        if key == 'flag_byte_00b6': quality += ['MODELED_ADC2_TRANSITION_WITNESS']
        if key == 'flag_byte_009e': quality += ['NO_CONTROLLED_TRANSITION_WITNESS']
        if key == 'flag_byte_08cf': quality += ['DIOLUM_TEV_BIT_TRANSITION_NOT_WITNESSED']
    return dict(vals, quality=Value('|'.join(quality).encode(),'flags','status evidence and validity'))

class NativeStatus1554Mixin:
    """Compose with approved existing policy; default superclass grants unchanged."""
    def __init__(self, *args, optional_1554_status=False, **kwargs):
        if type(optional_1554_status) is not bool:
            raise ValueError('explicit boolean optional_1554_status required')
        self.queries = (MappingProxyType({**super().queries, **STATUS_QUERIES})
                        if optional_1554_status else super().queries)
        super().__init__(*args, **kwargs)
    def decode(self, key, payload):
        if key in STATUS_QUERIES and key in self.queries:
            return decode_status(key, payload)
        return super().decode(key, payload)

class DME31Status1554(NativeStatus1554Mixin, NormalDME31):
    """Standalone fallback for Online52; use mixin with consolidated policy."""
