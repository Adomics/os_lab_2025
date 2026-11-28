import random
import uuid
from .base import BenchmarkBase

BLOCK=4096
LARGE=1024*1024
WORKLOADS=('sequential_write','sequential_read','random_read','small_files','metadata_stat','metadata_delete')

class Workload(BenchmarkBase):
    def __init__(self,name,storage,kind,count,seed=42):
        super().__init__(name,kind)
        self.storage=storage; self.count=count
        self.prefix='bench-'+uuid.uuid4().hex+'-'
        rng=random.Random(seed)
        self.large=rng.randbytes(LARGE); self.small=self.large[:BLOCK]
        self.offsets=[rng.randrange(LARGE//BLOCK)*BLOCK for _ in range(count)]
        self.keys=[]
    def key(self,i):
        return self.prefix+str(i)
    def setup(self):
        kind=self.workload
        if kind in ('sequential_read','metadata_stat','metadata_delete','random_read'):
            n=1 if kind=='random_read' else self.count
            for i in range(n):
                key=self.key(i); self.keys.append(key)
                self.storage.put(key,self.large if kind in ('sequential_read','random_read') else self.small)
    def run_iteration(self,i):
        s=self.storage; kind=self.workload; key=self.key(i)
        if kind in ('sequential_write','small_files'):
            data=self.large if kind=='sequential_write' else self.small
            self.keys.append(key); s.put(key,data); return len(data)
        if kind=='sequential_read':
            data=s.get(key)
            if data!=self.large: raise IOError('Wrong data')
            return len(data)
        if kind=='random_read':
            offset=self.offsets[i]; data=s.get(self.key(0),offset,BLOCK)
            if data!=self.large[offset:offset+BLOCK]: raise IOError('Wrong range')
            return len(data)
        if kind=='metadata_stat':
            if s.stat(key)!=BLOCK: raise IOError('Wrong size')
            return 0
        if kind=='metadata_delete':
            s.delete(key); return 0
        raise ValueError(kind)
    def cleanup(self):
        for key in self.keys:
            try:
                self.storage.delete(key)
            except Exception as e:
                print(f'Cleanup warning {key}: {e}')
