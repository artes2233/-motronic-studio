"""Offline demo: exclusive factory/read-only versus extended read-only 405 use."""
from dataclasses import dataclass
from enum import Enum
from threading import RLock
from typing import Protocol

class Mode(Enum):
    FACTORY_READ_ONLY='factory-read-only'
    ONLINE_READ_ONLY='online-read-only'

FACTORY=frozenset(('speed_display','load_display','hlm_adc0','dtc_first','dtc_next'))
ONLINE=FACTORY|frozenset(('speed_display_fd_check','load_display_fd_check','airflow_457c','speed_4472'))
EXTENSIONS_ENABLED=False
FUTURE_HOST_NAMESPACE='com.motronic405.online/v1'  # out-of-band host API, not a K/L opcode allocation

class OwnershipError(RuntimeError):pass

@dataclass(frozen=True)
class LinkSense:
    local_high_z: bool
    external_detached: bool
    peer_session_cleared: bool

class Interlock(Protocol):
    # Independently sampled interlock/driver/peer state; line quiet alone is NOT a proof.
    def sense(self)->LinkSense: ...
    # Both lines routed through break-before-make interlock; fail returns False.
    def claim_internal(self)->bool: ...
    def release_internal(self)->bool: ...
    # Internal path disconnected before external factory tool is allowed to drive.
    def expose_external_factory(self)->bool: ...
    def withdraw_external_factory(self)->bool: ...

@dataclass(frozen=True,eq=False)
class Lease:
    serial: int
    mode: Mode

class Switch:
    def __init__(self,link,interlock:Interlock):
        # Link/board privately owned; callers do not receive raw TX handle.
        self._link=link;self._lock=interlock;self._mutex=RLock()
        self._lease=None;self._next=0;self.phase='NEUTRAL';self.log=[]
    @property
    def mode(self):return self._lease.mode if self._lease else None
    def _set(self,phase,why):
        self.phase=phase; self.log.append((phase,why))
    def _quarantine(self,why):
        self._lease=None
        self._set('QUARANTINED',why)
    def _ready(self):
        if self.phase!='NEUTRAL':raise OwnershipError('existing route or quarantine')
        s=self._lock.sense()
        if not s.local_high_z or not s.external_detached or not s.peer_session_cleared:
            raise OwnershipError('independent high-Z, tester detachment, and cleared peer required')
    def _retire(self,why):
        self._lease=None
        try:
            opened=self._lock.release_internal()
            sz=self._lock.sense()
        except Exception:
            self._quarantine('interlock release failed');raise
        if not opened or not sz.local_high_z:
            self._quarantine('local high-Z release not independently confirmed');return
        # This only retires the internal owner. A subsequent _ready() still
        # requires peer clearance and no externally attached tester.
        self._set('NEUTRAL',why)
    def acquire(self,mode,witness):
        with self._mutex:
            if type(mode) is not Mode:raise OwnershipError('unsupported ownership mode')
            self._ready()
            # Check idle evidence before touching interlock; start rechecks.
            self._link._what_idle(witness,self._link.b.now())
            try:
                if not self._lock.claim_internal():raise OwnershipError('internal exclusivity not granted')
                self._link.start(witness)
            except Exception:
                # A failed/partial physical claim is treated as an interlock event.
                try:
                    if self._link.state!='FENCED':self._link.abort('acquire failed')
                finally:self._retire('acquire rejected')
                raise
            self._next+=1; self._lease=Lease(self._next,mode)
            self._set('INTERNAL','exclusive '+mode.value)
            return self._lease
    def _owner(self,lease):
        if self.phase not in ('INTERNAL','CLOSING') or self._lease is None or self._lease is not lease:
            raise OwnershipError('not the current exclusive owner')
    def _check_link_end(self):
        if self._lease is not None and self._link.state=='FENCED':
            self._retire(self._link.reason)
    def _check_interference(self):
        try: conflict=not self._lock.sense().external_detached
        except Exception:
            try:self._link.abort('interlock sensing unavailable')
            finally:self._check_link_end()
            raise
        if conflict:
            try:self._link.abort('external tester detected during internal ownership')
            finally:self._check_link_end()
        return conflict
    def allowed(self,mode):
        return FACTORY if mode is Mode.FACTORY_READ_ONLY else ONLINE
    def ask(self,lease,t,key):
        with self._mutex:
            self._owner(lease)
            if self.phase!='INTERNAL':raise OwnershipError('close already underway')
            allowed=self.allowed(lease.mode)
            if key not in allowed:raise OwnershipError('not in mode read-only allowlist')
            if self._check_interference():raise OwnershipError('external tester appeared')
            try:return self._link.request(t,key)
            finally:self._check_link_end()
    def read(self,lease,t,key,max_age):
        with self._mutex:
            self._owner(lease)
            if self.phase!='INTERNAL':raise OwnershipError('close already underway')
            allowed=self.allowed(lease.mode)
            if key not in allowed:raise OwnershipError('not in mode read-only allowlist')
            if self._check_interference():raise OwnershipError('external tester appeared')
            self._link.tick(t)
            self._check_link_end()
            self._owner(lease)
            return self._link.core.observation(t,key,max_age=max_age)
    def graceful(self,lease,t):
        with self._mutex:
            self._owner(lease)
            if self.phase=='CLOSING':return False
            if self._check_interference():raise OwnershipError('external tester appeared')
            try:
                accepted=self._link.close(t)
                if accepted:self._set('CLOSING','CMD06 pending local TX drain')
                return accepted
            finally:self._check_link_end()
    def force_release(self,lease,why='user disconnected'):
        with self._mutex:
            self._owner(lease)
            try:self._link.abort(why)
            finally:self._check_link_end()
    def ingest(self,event):
        with self._mutex:
            if self.phase not in ('INTERNAL','CLOSING'):return
            if self._check_interference():return
            try:self._link.event(event)
            finally:self._check_link_end()
    def tick(self,t):
        with self._mutex:
            if self.phase not in ('INTERNAL','CLOSING'):return
            if self._check_interference():return
            try:self._link.tick(t)
            finally:self._check_link_end()
    def yield_external_factory(self):
        with self._mutex:
            self._ready()
            try:
                if not self._lock.expose_external_factory():raise OwnershipError('factory route not independently confirmed')
                if not self._lock.sense().local_high_z:raise OwnershipError('internal path still active')
            except Exception:
                self._quarantine('possible partial external switch');raise
            self._set('EXTERNAL_FACTORY','stock tool path; no local K/L transmissions or parsing')
    def take_back(self):
        with self._mutex:
            if self.phase!='EXTERNAL_FACTORY':raise OwnershipError('no external factory route to withdraw')
            s=self._lock.sense()
            if not s.external_detached or not s.local_high_z:raise OwnershipError('cannot revoke active external tester')
            try:
                if not self._lock.withdraw_external_factory():raise OwnershipError('route neutral not confirmed')
                if not self._lock.sense().local_high_z:raise OwnershipError('internal path still active')
            except Exception:
                self._quarantine('possible partial external withdrawal');raise
            self._set('NEUTRAL','external detached; recheck peer clearance before any wake')
