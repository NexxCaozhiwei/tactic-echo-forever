from types import SimpleNamespace
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
import maintenance_lease

class Method:
    def __init__(self,func): self.func=func
    def __call__(self,*args): return self.func(*args)

def test_lease_denies_second_instance_and_releases():
    closed=[]
    kernel=SimpleNamespace(CreateMutexW=Method(lambda *args:11),CloseHandle=Method(lambda handle:closed.append(handle)))
    first=maintenance_lease.MaintenanceLease(kernel,last_error=lambda:0)
    assert first.acquire() and first.acquire(); first.close(); assert closed==[11]
    second=maintenance_lease.MaintenanceLease(kernel,last_error=lambda:183)
    assert not second.acquire() and closed==[11,11]
