import sqlite3
import threading
from contextlib import contextmanager


class Database:
    def __init__(self, db_path):
        self.db_path = db_path
        self.lock = threading.RLock()
        with self.transaction() as conn:
            conn.executescript('''
                CREATE TABLE IF NOT EXISTS files (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    path TEXT UNIQUE NOT NULL, mode INTEGER NOT NULL,
                    uid INTEGER NOT NULL, gid INTEGER NOT NULL,
                    size INTEGER NOT NULL DEFAULT 0,
                    atime REAL NOT NULL, mtime REAL NOT NULL, ctime REAL NOT NULL,
                    nlink INTEGER NOT NULL DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS file_data (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
                    chunk_index INTEGER NOT NULL, data BLOB NOT NULL,
                    UNIQUE(file_id, chunk_index)
                );
            ''')

    @contextmanager
    def transaction(self):
        # One transaction per callback; serialize threads to avoid lost updates.
        with self.lock:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            conn.execute('PRAGMA foreign_keys=ON')
            try:
                with conn:
                    yield conn
            finally:
                conn.close()
