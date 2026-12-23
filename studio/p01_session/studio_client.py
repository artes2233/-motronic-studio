"""Small Python client for the local Studio API. Does not retain old readings."""
import http.client
import json
import re
import time

class NativeProfileBlocked(RuntimeError):
    """HTTP 409, with the server's explanation available in .report."""
    def __init__(self, report):
        super().__init__('BLOCKED_NATIVE_PROFILE')
        self.report = report


class LocalStudio:
    def __init__(self, endpoint):
        self.host = endpoint['origin']
        if not re.fullmatch(r'127\.0\.0\.1:[1-9][0-9]{0,4}',self.host):
            raise ValueError('NUMERIC_LOOPBACK_REQUIRED')
        self.key = endpoint['key']
        self.run = None
        self.rev = 0
        self._sample = None
        self._expires = 0

    @property
    def sample(self):
        if time.monotonic_ns() >= self._expires:
            self._sample = None
        return self._sample

    def request(self, action, payload):
        self._sample = None
        start = time.monotonic_ns()
        conn = http.client.HTTPConnection(self.host,timeout=3)
        try:
            conn.request('POST','/studio/v1/'+action,json.dumps(payload).encode(),
                         {'Content-Type':'application/json','X-Studio-Key':self.key})
            res = conn.getresponse()
            data = json.loads(res.read())
            if res.status == 409 and action == 'open' and data.get('status') == 'BLOCKED_NATIVE_PROFILE':
                raise NativeProfileBlocked(data)
            if res.status>=400:
                raise RuntimeError(data['status'])
            if action!='open' and data.get('run_id')!=self.run:
                raise RuntimeError('FOREIGN_RUN')
            if data['fresh']:
                row = data['sample']
                if (action!='next' or data['status']!='FRESH_MODEL' or
                    data['revision']!=self.rev or row['run_id']!=self.run or
                    row['input_rev']!=self.rev or row['source']!='HOST_PLANT_MODEL_ONLY'
                    or row['native_ecu'] is not False):
                    raise RuntimeError('UNBOUND_RESPONSE')
                # Same host monotonic clock. Do not extend freshness during a slow transfer.
                self._expires = min(row['observed_monotonic_ns']+data['ttl_ns'],
                                    start+data['ttl_ns'])
                if time.monotonic_ns() >= self._expires:
                    raise RuntimeError('NO_FRESH')
                self._sample = row
            return data
        finally:
            conn.close()

    def _poll(self,action):
        for _ in range(3):
            reply = self.request(action,{'run_id':self.run,'revision':self.rev})
            if reply['status'] not in ('OPENING','QUEUED'):
                return reply
        raise TimeoutError('NO_FRESH')

    def open_model(self):
        r = self.request('open',{'profile':'model'})
        self.run,self.rev = r['run_id'],r['revision']
        return self._poll('next')

    def change(self,field,value):
        queued = self.request('input',dict(run_id=self.run,revision=self.rev,field=field,value=value))
        self.rev = queued['revision']
        ack = self._poll('applied')
        if ack['status']!='APPLIED':
            raise RuntimeError(ack['status'])
        receipt = ack['receipt']
        if (receipt['sequence']!=self.rev or receipt['run_id']!=self.run or
                receipt['field']!=field or receipt['value']!=value or
                receipt['apply_model_tick']!=queued['queue']['apply_model_tick']):
            raise RuntimeError('RECEIPT_MISMATCH')
        result = self._poll('next')
        if not result['fresh'] or result['sample']['last_apply']!=receipt:
            self._sample = None
            raise RuntimeError('NO_FRESH')
        return ack,result

    def close(self):
        result = self.request('close',dict(run_id=self.run))
        self.run = None
        return result

if __name__=='__main__':
    import sys
    app = LocalStudio(json.loads(sys.stdin.readline()))
    try:
        print(json.dumps(app.open_model()),flush=True)
        for field,value in [('load_pct',25),('air_c',-10)]:
            for res in app.change(field,value):
                print(json.dumps(res),flush=True)
    finally:
        if app.run:
            print(json.dumps(app.close()))
