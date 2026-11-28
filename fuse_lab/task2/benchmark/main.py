import argparse
import csv
import json
import platform
import sys
from dataclasses import asdict
from pathlib import Path
from .filesystem import Filesystem
from .workloads import Workload,WORKLOADS
from .visualize import plots


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--backend',choices=['all','s3fs','goofys','boto3','local'],default='all')
    p.add_argument('--s3fs',default='/mnt/s3fs'); p.add_argument('--goofys',default='/mnt/goofys')
    p.add_argument('--local',default='./local_smoke')
    p.add_argument('--endpoint',default='http://localhost:9000'); p.add_argument('--bucket',default='benchmark')
    p.add_argument('--count',type=int,default=100); p.add_argument('--small-count',type=int,default=1000)
    p.add_argument('--out',default='results'); p.add_argument('--init-bucket',action='store_true')
    p.add_argument('--workload',choices=WORKLOADS,nargs='+',default=list(WORKLOADS))
    p.add_argument('--plot-json',help='Rebuild plots from existing JSON')
    a=p.parse_args()
    if a.plot_json:
        plots(json.loads(Path(a.plot_json).read_text())['results'],a.out); return
    if a.count<1 or a.small_count<1: p.error('Counts must be positive')
    if a.init_bucket or a.backend in ('all','boto3'):
        from .native_s3 import NativeS3
        native=NativeS3(a.endpoint,a.bucket); native.ensure_bucket()
        if a.init_bucket: return
    stores={}
    if a.backend in ('all','s3fs'): stores['s3fs']=Filesystem(a.s3fs)
    if a.backend in ('all','goofys'): stores['goofys']=Filesystem(a.goofys)
    if a.backend in ('all','boto3'): stores['boto3']=native
    if a.backend=='local':
        Path(a.local).mkdir(parents=True,exist_ok=True); stores['local']=Filesystem(a.local,False)
    out=Path(a.out); out.mkdir(parents=True,exist_ok=True)
    results=[]
    for name,storage in stores.items():
        for kind in a.workload:
            count=a.small_count if kind=='small_files' else a.count
            r=asdict(Workload(name,storage,kind,count).run(count)); results.append(r)
            print(f"{name:7} {kind:18} {r['throughput_mbps']:8.2f} MB/s {r['iops']:8.2f} ops/s errors={r['errors']}",flush=True)
    (out/'results.json').write_text(json.dumps({'platform':platform.platform(),'python':sys.version,'count':a.count,'small_count':a.small_count,'results':results},indent=2))
    fields=[k for k in results[0] if k not in ('latencies_ms','error_messages')]
    with (out/'results.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore'); w.writeheader(); w.writerows(results)
    plots(results,out)
    if any(r['errors'] for r in results): sys.exit(1)

if __name__=='__main__': main()
