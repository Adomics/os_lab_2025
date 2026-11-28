import errno
import stat
import tempfile
import unittest
from pathlib import Path
from sqlitefs import SQLiteFS, Database, CHUNK


class TestSQLiteFS(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)/'test.db'
        self.fs = SQLiteFS(Database(self.path))
        self.addCleanup(self.tmp.cleanup)

    def error(self, code, fn, *args):
        with self.assertRaises(OSError) as e:
            fn(*args)
        self.assertEqual(e.exception.errno,code)

    def test_root_directories(self):
        f=self.fs
        self.assertTrue(stat.S_ISDIR(f.getattr('/')['st_mode']))
        f.mkdir('/a',0o755); f.mkdir('/a/b',0o755); f.create('/a/x',0o644)
        self.assertEqual(f.readdir('/a'),['.','..','b','x'])
        self.assertEqual(f.getattr('/')['st_nlink'],3)
        self.error(errno.ENOTEMPTY,f.rmdir,'/a')
        f.unlink('/a/x'); f.rmdir('/a/b'); f.rmdir('/a')
        self.assertEqual(f.readdir('/'),['.','..'])

    def test_data(self):
        f=self.fs; f.create('/f',0o644); f.open('/f',0)
        data=bytes(range(256))*40
        self.assertEqual(f.write('/f',data,0),len(data))
        self.assertEqual(f.read('/f',100,CHUNK-20),data[CHUNK-20:CHUNK+80])
        f.write('/f',b'ABC',CHUNK-1)
        self.assertEqual(f.read('/f',3,CHUNK-1),b'ABC')
        self.assertEqual(f.read('/f',10,20000),b'')
        self.assertEqual(f.write('/f',b'',0),0)
        f.flush('/f',0); f.fsync('/f',False,0); f.release('/f',0)
        f.unlink('/f')
        with f.db.transaction() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM file_data').fetchone()[0],0)

    def test_sparse_truncate(self):
        f=self.fs; f.create('/f',0o600); f.write('/f',b'abc',CHUNK+5)
        self.assertEqual(f.read('/f',CHUNK+8,0),b'\0'*(CHUNK+5)+b'abc')
        f.truncate('/f',CHUNK+6); f.truncate('/f',CHUNK+10)
        self.assertEqual(f.read('/f',5,CHUNK+5),b'a\0\0\0\0')
        f.truncate('/f',0); self.assertEqual(f.read('/f',1,0),b'')
        self.error(errno.EINVAL,f.truncate,'/f',-1)

    def test_metadata_persistence(self):
        f=self.fs; f.create('/f',0o644); f.write('/f',b'hello',0)
        f.chmod('/f',0o600); f.chown('/f',123,456); f.chown('/f',-1,-1)
        f.utimens('/f',(12,34)); a=f.getattr('/f')
        self.assertEqual((stat.S_IMODE(a['st_mode']),a['st_uid'],a['st_gid'],a['st_atime'],a['st_mtime']),(0o600,123,456,12,34))
        f.utimens('/f')
        f=SQLiteFS(Database(self.path)); self.assertEqual(f.read('/f',5,0),b'hello')

    def test_rename(self):
        f=self.fs; f.mkdir('/a',0o755); f.mkdir('/b',0o755); f.create('/a/x',0o644)
        f.write('/a/x',b'x',0); f.rename('/a','/b'); f.rename('/b/x','/b/x')
        self.assertEqual(f.read('/b/x',1,0),b'x')
        f.create('/y',0o644); f.rename('/b/x','/y'); self.assertEqual(f.read('/y',1,0),b'x')
        self.error(errno.EINVAL,f.rename,'/b','/b/z')
        self.error(errno.EBUSY,f.rename,'/','/z')
        self.error(errno.ENOTDIR,f.rename,'/b','/y')
        self.error(errno.EISDIR,f.rename,'/y','/b')
        f.mkdir('/c',0o755); f.create('/c/x',0o644)
        self.error(errno.ENOTEMPTY,f.rename,'/b','/c')

    def test_errors(self):
        f=self.fs; f.create('/f',0o644)
        self.error(errno.ENOENT,f.getattr,'/absent')
        self.error(errno.EEXIST,f.create,'/f',0o644)
        self.error(errno.ENOENT,f.create,'/a/b',0o644)
        self.error(errno.ENOTDIR,f.mkdir,'/f/a',0o755)
        self.error(errno.ENOTDIR,f.readdir,'/f')
        self.error(errno.EISDIR,f.unlink,'/')
        self.error(errno.EBUSY,f.rmdir,'/')
        self.error(errno.EISDIR,f.read,'/',1,0)

if __name__=='__main__': unittest.main()
