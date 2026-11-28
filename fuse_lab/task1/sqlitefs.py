#!/usr/bin/env python3
import argparse
import errno
import os
import stat
import time
from database import Database

try:
    from fuse import FUSE, FuseOSError, Operations, fuse_get_context
except (ImportError, OSError, RuntimeError):  # unit tests without libfuse
    FUSE = None
    class Operations:
        pass
    class FuseOSError(OSError):
        def __init__(self, code):
            super().__init__(code, os.strerror(code))
    def fuse_get_context():
        return os.getuid(), os.getgid(), os.getpid()

CHUNK = 4096


class SQLiteFS(Operations):
    def __init__(self, database):
        self.db = database
        with self.db.transaction() as c:
            if not self._find(c, '/'):
                self._insert(c, '/', stat.S_IFDIR | 0o755, os.getuid(), os.getgid())

    def _find(self, c, path):
        return c.execute('SELECT * FROM files WHERE path=?', (path,)).fetchone()

    def _row(self, c, path):
        row = self._find(c, path)
        if row is None:
            raise FuseOSError(errno.ENOENT)
        return row

    def _directory(self, c, path):
        row = self._row(c, path)
        if not stat.S_ISDIR(row['mode']):
            raise FuseOSError(errno.ENOTDIR)
        return row

    def _file(self, c, path):
        row = self._row(c, path)
        if not stat.S_ISREG(row['mode']):
            raise FuseOSError(errno.EISDIR)
        return row

    def _insert(self, c, path, mode, uid, gid):
        now = time.time()
        c.execute('INSERT INTO files(path,mode,uid,gid,atime,mtime,ctime,nlink) VALUES(?,?,?,?,?,?,?,?)',
                  (path, mode, uid, gid, now, now, now, 2 if stat.S_ISDIR(mode) else 1))

    def _children(self, c, path):
        prefix = path.rstrip('/') + '/'
        return [r for r in c.execute('SELECT * FROM files WHERE substr(path,1,?)=? AND path!=?',
                                     (len(prefix), prefix, path))
                if '/' not in r['path'][len(prefix):]]

    def _touch_parent(self, c, path, delta=0):
        now = time.time()
        c.execute('UPDATE files SET nlink=nlink+?,mtime=?,ctime=? WHERE path=?',
                  (delta, now, now, os.path.dirname(path)))

    def _create(self, path, mode, directory):
        with self.db.transaction() as c:
            if self._find(c, path):
                raise FuseOSError(errno.EEXIST)
            self._directory(c, os.path.dirname(path))
            # fuse_get_context only valid inside a mounted callback; unit tests use process uid.
            uid, gid = os.getuid(), os.getgid()
            if getattr(self, 'mounted', False):
                uid, gid, _ = fuse_get_context()
            self._insert(c, path, (stat.S_IFDIR if directory else stat.S_IFREG) | (mode & 0o7777), uid, gid)
            self._touch_parent(c, path, int(directory))
        return 0

    def create(self, path, mode, fi=None):
        return self._create(path, mode, False)

    def mkdir(self, path, mode):
        return self._create(path, mode, True)

    def getattr(self, path, fh=None):
        with self.db.transaction() as c:
            r = self._row(c, path)
            return {'st_' + k: r[k] for k in ('mode','uid','gid','size','atime','mtime','ctime','nlink')}

    def readdir(self, path, fh=None):
        with self.db.transaction() as c:
            self._directory(c, path)
            return ['.', '..'] + sorted(os.path.basename(r['path']) for r in self._children(c, path))

    def open(self, path, flags):
        with self.db.transaction() as c:
            self._file(c, path)
        return 0

    def _chunk(self, c, fid, index):
        row = c.execute('SELECT data FROM file_data WHERE file_id=? AND chunk_index=?', (fid,index)).fetchone()
        return (bytes(row[0]) if row else b'').ljust(CHUNK, b'\0')

    def _save_chunk(self, c, fid, index, data):
        c.execute('INSERT INTO file_data(file_id,chunk_index,data) VALUES(?,?,?) '
                  'ON CONFLICT(file_id,chunk_index) DO UPDATE SET data=excluded.data', (fid,index,bytes(data)))

    def read(self, path, size, offset, fh=None):
        with self.db.transaction() as c:
            r = self._file(c, path)
            end = min(r['size'], offset + size)
            out = bytearray()
            while offset < end:
                idx, pos = divmod(offset, CHUNK)
                n = min(end-offset, CHUNK-pos)
                out.extend(self._chunk(c,r['id'],idx)[pos:pos+n])
                offset += n
            c.execute('UPDATE files SET atime=? WHERE id=?', (time.time(),r['id']))
            return bytes(out)

    def write(self, path, data, offset, fh=None):
        with self.db.transaction() as c:
            r = self._file(c, path)
            if not data:
                return 0
            done = 0
            while done < len(data):
                idx,pos = divmod(offset+done,CHUNK)
                n = min(len(data)-done,CHUNK-pos)
                chunk = bytearray(self._chunk(c,r['id'],idx))
                chunk[pos:pos+n] = data[done:done+n]
                self._save_chunk(c,r['id'],idx,chunk)
                done += n
            now = time.time()
            c.execute('UPDATE files SET size=?,mtime=?,ctime=? WHERE id=?',
                      (max(r['size'],offset+done),now,now,r['id']))
            return done

    def truncate(self, path, length, fh=None):
        if length < 0:
            raise FuseOSError(errno.EINVAL)
        with self.db.transaction() as c:
            r = self._file(c, path)
            if length < r['size']:
                index, pos = divmod(length, CHUNK)
                c.execute('DELETE FROM file_data WHERE file_id=? AND chunk_index>=?', (r['id'],index+bool(pos)))
                if pos:
                    data = self._chunk(c,r['id'],index)[:pos]
                    self._save_chunk(c,r['id'],index,data)
            now = time.time()
            c.execute('UPDATE files SET size=?,mtime=?,ctime=? WHERE id=?', (length,now,now,r['id']))
        return 0

    def unlink(self, path):
        with self.db.transaction() as c:
            self._file(c,path)
            c.execute('DELETE FROM files WHERE path=?',(path,))
            self._touch_parent(c,path)
        return 0

    def rmdir(self, path):
        with self.db.transaction() as c:
            self._directory(c,path)
            if path == '/':
                raise FuseOSError(errno.EBUSY)
            if self._children(c,path):
                raise FuseOSError(errno.ENOTEMPTY)
            c.execute('DELETE FROM files WHERE path=?',(path,))
            self._touch_parent(c,path,-1)
        return 0

    def chmod(self, path, mode):
        with self.db.transaction() as c:
            r = self._row(c,path)
            c.execute('UPDATE files SET mode=?,ctime=? WHERE id=?', (stat.S_IFMT(r['mode']) | (mode & 0o7777),time.time(),r['id']))
        return 0

    def chown(self, path, uid, gid):
        with self.db.transaction() as c:
            r = self._row(c,path)
            c.execute('UPDATE files SET uid=?,gid=?,ctime=? WHERE id=?',
                      (r['uid'] if uid in (-1,4294967295) else uid,r['gid'] if gid in (-1,4294967295) else gid,time.time(),r['id']))
        return 0

    def utimens(self, path, times=None):
        with self.db.transaction() as c:
            r = self._row(c,path)
            a,m = times or (time.time(),time.time())
            c.execute('UPDATE files SET atime=?,mtime=?,ctime=? WHERE id=?',(a,m,time.time(),r['id']))
        return 0

    def rename(self, old, new):
        with self.db.transaction() as c:
            r = self._row(c,old)
            if old == new:
                return 0
            if old == '/' or new == '/':
                raise FuseOSError(errno.EBUSY)
            isdir = stat.S_ISDIR(r['mode'])
            if isdir and new.startswith(old+'/'):
                raise FuseOSError(errno.EINVAL)
            self._directory(c,os.path.dirname(new))
            target = self._find(c,new)
            if target:
                if stat.S_ISDIR(target['mode']) != isdir:
                    raise FuseOSError(errno.ENOTDIR if isdir else errno.EISDIR)
                if isdir and self._children(c,new):
                    raise FuseOSError(errno.ENOTEMPTY)
                c.execute('DELETE FROM files WHERE path=?',(new,))
                self._touch_parent(c,new,-int(isdir))
            prefix = old+'/'
            rows = c.execute('SELECT id,path FROM files WHERE path=? OR substr(path,1,?)=?',(old,len(prefix),prefix)).fetchall()
            for row in rows:
                c.execute('UPDATE files SET path=?,ctime=? WHERE id=?',(new+row['path'][len(old):],time.time(),row['id']))
            self._touch_parent(c,old,-int(isdir))
            self._touch_parent(c,new,int(isdir))
        return 0

    def flush(self,path,fh):
        return 0  # writes already committed

    def fsync(self,path,datasync,fh):
        return 0

    def release(self,path,fh):
        return 0


def main():  # pragma: no cover (requires real FUSE)
    p = argparse.ArgumentParser()
    p.add_argument('mountpoint')
    p.add_argument('--database',default='test.db')
    p.add_argument('--foreground',action='store_true')
    a = p.parse_args()
    if FUSE is None:
        p.error('Install fusepy and libfuse2 in WSL first')
    fs = SQLiteFS(Database(os.path.abspath(a.database)))
    fs.mounted = True
    FUSE(fs,a.mountpoint,foreground=a.foreground,default_permissions=True)


if __name__ == '__main__':  # pragma: no cover
    main()
