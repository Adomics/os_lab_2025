import tempfile
import unittest
from pathlib import Path
from app.hybrid_storage import HybridStorageManager,StorageTier

class TestHybrid(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.m=self.manager()
    def manager(self):
        return HybridStorageManager(*(self.root/x for x in ('hot','warm','cold')),hot_age=7,cold_age=30)
    def test_migration_and_promotion(self):
        m=self.m; meta=m.put('a',b'abc'); t=meta.last_accessed
        self.assertEqual(m.migrate(t+8),[('a','hot','warm')]); self.assertFalse((self.root/'hot'/meta.object_id).exists())
        self.assertEqual(m.migrate(t+31),[('a','warm','cold')]); self.assertTrue((self.root/'cold'/meta.object_id).exists())
        m=self.manager(); self.assertEqual(m.get('a'),b'abc'); self.assertEqual(m.status()['files'][0]['tier'],StorageTier.HOT)
        self.assertEqual(m.status()['files'][0]['access_count'],2)
    def test_corruption(self):
        m=self.m; meta=m.put('a',b'abc'); (self.root/'hot'/meta.object_id).write_bytes(b'bad')
        with self.assertRaises(IOError): m.migrate(meta.last_accessed+8)
        self.assertEqual(m.status()['files'][0]['tier'],StorageTier.HOT)
    def test_overwrite(self):
        m=self.m; old=m.put('a',b'a'); m.put('a',b'b'); self.assertEqual(m.get('a'),b'b')
        self.assertFalse((self.root/'hot'/old.object_id).exists()); self.assertIsNone(m.get('unknown'))
        with self.assertRaises(ValueError): m.put('../bad',b'x')
if __name__=='__main__': unittest.main()
