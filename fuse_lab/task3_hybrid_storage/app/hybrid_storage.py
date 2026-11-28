import hashlib
import json
import os
import time
import uuid
import fcntl
from contextlib import contextmanager
from dataclasses import dataclass, asdict, replace
from enum import Enum
from pathlib import Path

class StorageTier(str, Enum):
    HOT='hot'; WARM='warm'; COLD='cold'

@dataclass
class FileMetadata:
    filename: str
    tier: StorageTier
    size: int
    created_at: float
    last_accessed: float
    access_count: int
    checksum: str
    object_id: str

class HybridStorageManager:
    def __init__(self,hot_path,warm_path,cold_path,metadata_path=None,hot_age=7*86400,cold_age=30*86400):
        self.paths=dict(zip(StorageTier,map(Path,(hot_path,warm_path,cold_path))))
        for p in self.paths.values(): p.mkdir(parents=True,exist_ok=True)
        self.meta_path=Path(metadata_path or self.paths[StorageTier.HOT]/'metadata.json')
        self.meta_path.parent.mkdir(parents=True,exist_ok=True)
        self.lock_path=self.meta_path.with_suffix('.lock')
        self.hot_age=hot_age; self.cold_age=cold_age
        if not 0 <= hot_age < cold_age: raise ValueError('Expected 0 <= hot_age < cold_age')
        self.metadata={}

    @contextmanager
    def _locked(self):
        # Serialize CLI and background migrator processes; reload the durable index.
        with self.lock_path.open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            if self.meta_path.exists():
                raw=json.loads(self.meta_path.read_text())
                self.metadata={k:FileMetadata(**dict(v,tier=StorageTier(v['tier']))) for k,v in raw.items()}
            else: self.metadata={}
            yield

    def _save(self):
        temp=self.meta_path.with_suffix('.tmp')
        with temp.open('w') as f:
            json.dump({k:asdict(v) for k,v in self.metadata.items()},f,indent=2)
            f.flush(); os.fsync(f.fileno())
        os.replace(temp,self.meta_path)

    def _path(self,meta,tier=None):
        return self.paths[tier or meta.tier]/meta.object_id

    @staticmethod
    def _checksum(data): return hashlib.sha256(data).hexdigest()

    def _verify(self,path,meta):
        data=path.read_bytes()
        if len(data)!=meta.size or self._checksum(data)!=meta.checksum:
            raise IOError(f'Checksum mismatch: {meta.filename}')
        return data

    @staticmethod
    def _remove(path):
        try: path.unlink(missing_ok=True)
        except OSError as e: print(f'Warning: stale copy {path}: {e}',flush=True)

    def put(self,filename,data):
        if not filename or filename in ('.','..') or '/' in filename or '\\' in filename:
            raise ValueError('Use a simple filename')
        with self._locked():
            old=self.metadata.get(filename); now=time.time()
            meta=FileMetadata(filename,StorageTier.HOT,len(data),old.created_at if old else now,now,
                              1,self._checksum(data),uuid.uuid4().hex)
            path=self._path(meta); path.write_bytes(data); self._verify(path,meta)
            self.metadata[filename]=meta
            self._save()  # commit new location before deleting old version
            if old: self._remove(self._path(old))
            return meta

    def _move(self,filename,target):
        meta=self.metadata[filename]
        if meta.tier==target: return
        source=self._path(meta); dest=self._path(meta,target)
        data=self._verify(source,meta)
        dest.write_bytes(data); self._verify(dest,meta)
        self.metadata[filename]=replace(meta,tier=target)
        self._save()  # source remains valid if copying or metadata update fails
        self._remove(source)

    def get(self,filename):
        with self._locked():
            meta=self.metadata.get(filename)
            if meta is None: return None
            if meta.tier!=StorageTier.HOT:
                self._move(filename,StorageTier.HOT)
                meta=self.metadata[filename]
            data=self._verify(self._path(meta),meta)
            self.metadata[filename]=replace(meta,last_accessed=time.time(),access_count=meta.access_count+1)
            self._save()
            return data

    def migrate(self,now=None):
        with self._locked():
            now=time.time() if now is None else now
            moves=[]
            for filename,meta in list(self.metadata.items()):
                age=now-meta.last_accessed
                target=None
                if meta.tier==StorageTier.HOT and age>self.hot_age: target=StorageTier.WARM
                elif meta.tier==StorageTier.WARM and age>self.cold_age: target=StorageTier.COLD
                if target:
                    self._move(filename,target); moves.append((filename,meta.tier.value,target.value))
            return moves

    def status(self):
        with self._locked():
            totals={t.value:{'files':0,'bytes':0} for t in StorageTier}
            files=[]
            for meta in self.metadata.values():
                totals[meta.tier.value]['files']+=1; totals[meta.tier.value]['bytes']+=meta.size
                files.append(asdict(meta))
            return {'tiers':totals,'files':files}
