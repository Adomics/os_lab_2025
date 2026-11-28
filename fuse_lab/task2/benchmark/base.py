from abc import ABC, abstractmethod
import time
from .metrics import calculate

class Storage(ABC):
    @abstractmethod
    def put(self,key,data): ...
    @abstractmethod
    def get(self,key,offset=None,size=None): ...
    @abstractmethod
    def stat(self,key): ...
    @abstractmethod
    def delete(self,key): ...

class BenchmarkBase(ABC):
    def __init__(self,name,workload):
        self.name=name
        self.workload=workload
    @abstractmethod
    def setup(self): ...
    @abstractmethod
    def run_iteration(self,i): ...
    @abstractmethod
    def cleanup(self): ...

    def run(self,iterations):
        latencies=[]; errors=[]; total=0
        try:
            self.setup()
            start=time.perf_counter()
            for i in range(iterations):
                t=time.perf_counter()
                try:
                    total+=self.run_iteration(i)
                except Exception as exc:
                    errors.append(f'{i}: {type(exc).__name__}: {exc}')
                else:
                    latencies.append((time.perf_counter()-t)*1000)
            elapsed=time.perf_counter()-start
        finally:
            self.cleanup()
        return calculate(self.name,self.workload,total,elapsed,latencies,errors)
