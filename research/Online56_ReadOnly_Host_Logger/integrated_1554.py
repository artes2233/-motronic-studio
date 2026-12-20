"""Optional 20-slot scheduler and ownership integration; no hardware driver."""
from ads_link import AdsLink
from coordinated import CoordinatedCore, CoordinatedSwitch, Poller, CYCLE
from ownership import Mode
from status_1554 import NativeStatus1554Mixin, STATUS_QUERIES

class Core1554(NativeStatus1554Mixin, CoordinatedCore):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, optional_1554_status=True, **kwargs)

class Normal1554Link(AdsLink):
    def __init__(self, board, *, source_profile, **kwargs):
        if source_profile != 'DIOLUM_DME31_NORMAL':
            raise ValueError('explicit normal scope required')
        super().__init__(board, core_class=Core1554, **kwargs)

class Normal1554Switch(CoordinatedSwitch):
    def __init__(self, link, interlock):
        if type(link) is not Normal1554Link:
            raise ValueError('normal 1554 link required')
        super().__init__(link, interlock)
    def allowed(self, mode):
        keys = super().allowed(mode)
        return keys | STATUS_QUERIES.keys() if mode is Mode.ONLINE_READ_ONLY else keys

CYCLE1554=(CYCLE[:4]+('road_count_0842',)+CYCLE[4:8]+('flag_byte_00b6',)+
           CYCLE[8:12]+('flag_byte_009e',)+CYCLE[12:]+('flag_byte_08cf',))

class Poller1554(Poller):
    def __init__(self, switch, lease, *, include_status=False, dtc_budget=16):
        if type(switch) is not Normal1554Switch or type(include_status) is not bool:
            raise ValueError('explicit opt-in and compatible switch required')
        super().__init__(switch, lease, dtc_budget=dtc_budget)
        self.cycle = CYCLE1554 if include_status else CYCLE
    def request_dtc(self):
        if not self._live():return False
        core=self.switch._link.core
        in_flight=int(self.pending is not None and core.state!='READY')
        return core.completed+in_flight+2<=127 and super().request_dtc()
