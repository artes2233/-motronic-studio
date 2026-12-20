"""P01 implementation of the P02 boundary for the v120 §0E4 software Plant."""
from pathlib import Path
from hashlib import sha256
import sys
from copy import deepcopy

BASE = Path(__file__).resolve().parent / 'model'
MODEL_ID = '43c40ea63e7b6882619038d08d82ca0c8d60fe57b606193f86dc509a653e579a'
PIN = 'fe3e6a212b5481739bb597a0005eb7d92bc006f2f1063539f793b7e839476c28'
path = BASE / 'run_plant.py'
if path.is_symlink() or sha256(path.read_bytes()).hexdigest() != PIN:
    raise RuntimeError('MODEL_SESSION_SOURCE_MISMATCH')
sys.path.insert(0, str(BASE))
import run_plant as plant
if Path(plant.__file__).resolve() != path:
    raise RuntimeError('MODEL_MODULE_PATH')
MATH, LEAD = plant.boot_math()
for name in ('engine_physics', 'plant_core'):
    if Path(sys.modules[name].__file__).resolve() != BASE / (name+'.py'):
        raise RuntimeError('MODEL_MODULE_PATH')

class P02Plant(plant.Session):
    """Capture the producer's first publish at source under its original lock."""
    def __init__(self, lock, deliver, terminal):
        super().__init__(MATH, LEAD)
        self.lock = lock
        self.deliver, self.terminal = deliver, terminal

    def open_model(self):
        return self.start({'scope': plant.SCOPE})['run_id']

    def queue(self, run_id, field, value, revision):
        return self.accept(dict(run_id=run_id, field=field, value=value, seen_rev=revision))

    def step(self):
        with self.lock:
            try:
                if not super().step():
                    return False
                self.deliver(self, deepcopy(self.sample))
                return self.phase_name == 'ACTIVE'
            except Exception:
                self.clear('HOLD')
                return False

    def clear(self, terminal):
        with self.lock:
            super().clear(terminal)
            self.terminal(self, terminal)

    def close_model(self):
        self.stop({'run_id': self.run_id})
