import argparse
import json
import os
import shlex
import time
import uuid
from pathlib import Path
from .hybrid_storage import HybridStorageManager


def execute(m,line):
    args=shlex.split(line)
    if not args: return True
    cmd,*a=args
    if cmd in ('exit','quit'): return False
    if cmd=='put' and len(a)>=2:
        print(json.dumps(vars(m.put(a[0],' '.join(a[1:]).encode())),ensure_ascii=False))
    elif cmd=='putfile' and len(a)==2:
        print(json.dumps(vars(m.put(a[0],Path(a[1]).read_bytes()))))
    elif cmd=='get' and len(a)==1:
        data=m.get(a[0]); print('Not found' if data is None else data.decode(errors='replace'))
    elif cmd=='getfile' and len(a)==2:
        data=m.get(a[0])
        if data is None: print('Not found')
        else: Path(a[1]).write_bytes(data); print(f'{len(data)} bytes')
    elif cmd=='status' and not a: print(json.dumps(m.status(),indent=2,ensure_ascii=False))
    elif cmd=='migrate' and not a: print(m.migrate())
    else: print('put NAME TEXT | putfile NAME PATH | get NAME | getfile NAME PATH | status | migrate | exit')
    return True


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--daemon',action='store_true'); p.add_argument('--interval',type=float,default=60)
    p.add_argument('--root',default='/data'); p.add_argument('--warm',default='/mnt/s3')
    p.add_argument('--command',help='Execute a single CLI command')
    p.add_argument('--demo',action='store_true',help='Isolated demo with accelerated migration thresholds')
    a=p.parse_args(); root=Path(a.root)
    if a.demo:
        # Isolated namespace: never change the normal storage metadata or files.
        demo='demo-'+uuid.uuid4().hex[:8]
        base=root/'demo'/demo; warm=Path(a.warm)/demo
        m=HybridStorageManager(base/'hot',warm,base/'cold',base/'metadata.json',hot_age=1,cold_age=2)
        m.put('test.txt',b'Hello, Hybrid Storage!'); print('HOT:',m.status()['tiers'])
        time.sleep(1.1); print('Migration:',m.migrate()); print('WARM:',m.status()['tiers'])
        time.sleep(1.1); print('Migration:',m.migrate()); print('COLD:',m.status()['tiers'])
        print('get:',m.get('test.txt')); print('Promoted:',m.status()['tiers']); return
    m=HybridStorageManager(root/'hot',a.warm,root/'cold',root/'meta'/'metadata.json')
    if a.daemon:
        if a.interval<=0: p.error('interval must be positive')
        while True:
            try:
                moves=m.migrate()
                if moves: print('Migration:',moves,flush=True)
            except Exception as e: print('Migration error:',e,flush=True)
            time.sleep(a.interval)
    elif a.command: execute(m,a.command)
    else:
        print('Hybrid storage CLI. Commands: put, putfile, get, getfile, status, migrate, exit')
        while True:
            try:
                if not execute(m,input('> ')): break
            except (EOFError,KeyboardInterrupt): break
            except Exception as e: print('Error:',e)

if __name__=='__main__': main()
