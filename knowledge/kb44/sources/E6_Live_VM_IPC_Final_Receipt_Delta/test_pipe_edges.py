import sys,time
from vm_bridge import Pipe,OutcomeUnknown
def rejected(p,f):
 try:
  try:f()
  except OutcomeUnknown:return
  raise AssertionError('expected fail closed')
 finally:p.close()
p=Pipe([sys.executable,'-c','import time;time.sleep(1)']);p.rest=b'OK\n'
rejected(p,lambda:p.receive(time.monotonic_ns()-1,128))
p=Pipe([sys.executable,'-c','import time;time.sleep(1)']);p.rest=b'OK\nSURPRISE\n'
rejected(p,lambda:p.receive(time.monotonic_ns()+1000000000,128))
p=Pipe([sys.executable,'-c','import time;time.sleep(1)'])
def saturate():
 for _ in range(200000):p.send(b'1'*512)
rejected(p,saturate)
print('late buffered reply, unsolicited suffix, saturated pipe fail closed PASS')
