from dataclasses import dataclass
import math
from statistics import mean

@dataclass
class BenchmarkResult:
    name: str
    workload: str
    throughput_mbps: float
    iops: float
    latency_avg_ms: float | None
    latency_p95_ms: float | None
    latency_p99_ms: float | None
    errors: int
    operations: int
    seconds: float
    bytes_processed: int
    latencies_ms: list
    error_messages: list


def percentile(values, p):
    if not values:
        return None
    values=sorted(values)
    i=(len(values)-1)*p/100
    lo=math.floor(i); hi=math.ceil(i)
    return values[lo]+(values[hi]-values[lo])*(i-lo)


def calculate(name, workload, nbytes, seconds, latencies, errors):
    return BenchmarkResult(name,workload,nbytes/1e6/seconds,len(latencies)/seconds,
                           mean(latencies) if latencies else None,percentile(latencies,95),
                           percentile(latencies,99),len(errors),len(latencies),seconds,nbytes,latencies,errors)
