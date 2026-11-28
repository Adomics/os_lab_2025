from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


def plots(results,out):
    out=Path(out); out.mkdir(parents=True,exist_ok=True)
    for kind in dict.fromkeys(r['workload'] for r in results):
        rows=[r for r in results if r['workload']==kind]
        names=[r['name'] for r in rows]
        for metric,label in [('throughput_mbps','Throughput (MB/s)'),('iops','Operations/s')]:
            if metric=='throughput_mbps' and kind.startswith('metadata'): continue
            fig,ax=plt.subplots(figsize=(7,4))
            bars=ax.bar(names,[r[metric] for r in rows]); ax.bar_label(bars,fmt='%.2f')
            ax.set_ylabel(label); ax.set_title(kind); ax.margins(y=.15)
            fig.tight_layout(); fig.savefig(out/f'{kind}_{metric}.png',dpi=150); plt.close(fig)
        fig,ax=plt.subplots(figsize=(7,4))
        for j,(m,label) in enumerate([('latency_avg_ms','avg'),('latency_p95_ms','p95'),('latency_p99_ms','p99')]):
            x=[i+(j-1)*.25 for i in range(len(rows)) if rows[i][m] is not None]
            y=[r[m] for r in rows if r[m] is not None]
            ax.bar(x,y,width=.25,label=label)
        ax.set_xticks(range(len(names)),names); ax.set_ylabel('Latency (ms)'); ax.set_title(kind); ax.legend()
        fig.tight_layout(); fig.savefig(out/f'{kind}_latency.png',dpi=150); plt.close(fig)
