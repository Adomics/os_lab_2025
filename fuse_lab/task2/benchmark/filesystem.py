from pathlib import Path
from .base import Storage

class Filesystem(Storage):
    def __init__(self,root,require_mount=True):
        self.root=Path(root)
        if not self.root.is_dir() or (require_mount and not self.root.is_mount()):
            raise RuntimeError(f'Not a mounted filesystem: {root}')
    def put(self,key,data):
        # close() is included in the measured time; no random overwrite for goofys.
        with (self.root/key).open('wb') as f:
            f.write(data)
    def get(self,key,offset=None,size=None):
        with (self.root/key).open('rb') as f:
            if offset is not None:
                f.seek(offset)
            return f.read() if size is None else f.read(size)
    def stat(self,key):
        return (self.root/key).stat().st_size
    def delete(self,key):
        (self.root/key).unlink(missing_ok=True)
