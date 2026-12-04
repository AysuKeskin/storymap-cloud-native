"""
Download Cloud Monitoring metrics for the time window of an experiment.

    python fetch_gcp_metrics.py results/e1-step --project cmpe-cloud-assignment

The window is taken from the experiment's metrics.csv (first and last row).
Writes gcp_metrics.csv with one row per minute:
  mysql_cpu_pct   CPU utilisation of mysql-vm (Compute Engine agentless metric)
  lb_rps          requests/s seen by the external load balancer
  lb_p50_ms, lb_p95_ms   load-balancer total latency percentiles
Uses Application Default Credentials (gcloud auth application-default login).
"""
import argparse
import csv
import os
from datetime import datetime, timedelta

from google.cloud import monitoring_v3
from google.protobuf.timestamp_pb2 import Timestamp


def window(result_dir):
    with open(os.path.join(result_dir, 'metrics.csv')) as f:
        rows = list(csv.DictReader(f))
    start = datetime.fromisoformat(rows[0]['time']) - timedelta(minutes=1)
    end = datetime.fromisoformat(rows[-1]['time']) + timedelta(minutes=1)
    return start, end


def interval(start, end):
    s, e = Timestamp(), Timestamp()
    s.FromDatetime(start)
    e.FromDatetime(end)
    return monitoring_v3.TimeInterval(start_time=s, end_time=e)


def query(client, project, flt, iv, aligner, reducer=None, percentile_field=None):
    agg = monitoring_v3.Aggregation(alignment_period={'seconds': 60}, per_series_aligner=aligner)
    if reducer:
        agg.cross_series_reducer = reducer
    series = client.list_time_series(request={
        'name': f'projects/{project}', 'filter': flt, 'interval': iv,
        'view': monitoring_v3.ListTimeSeriesRequest.TimeSeriesView.FULL, 'aggregation': agg})
    out = {}
    for ts in series:
        for point in ts.points:
            t = point.interval.end_time.replace(tzinfo=None).isoformat(timespec='minutes')
            v = point.value
            out[t] = out.get(t, 0) + (v.double_value or v.int64_value)
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument('result_dir')
    p.add_argument('--project', default='cmpe-cloud-assignment')
    a = p.parse_args()
    client = monitoring_v3.MetricServiceClient()
    iv = interval(*window(a.result_dir))
    A = monitoring_v3.Aggregation.Aligner
    R = monitoring_v3.Aggregation.Reducer

    cols = {
        'mysql_cpu_pct': query(client, a.project,
            'metric.type="compute.googleapis.com/instance/cpu/utilization" '
            'AND metric.labels.instance_name="mysql-vm"', iv, A.ALIGN_MEAN),
        'lb_rps': query(client, a.project,
            'metric.type="loadbalancing.googleapis.com/https/request_count"', iv,
            A.ALIGN_RATE, R.REDUCE_SUM),
        'lb_p50_ms': query(client, a.project,
            'metric.type="loadbalancing.googleapis.com/https/total_latencies"', iv,
            A.ALIGN_DELTA, R.REDUCE_PERCENTILE_50),
        'lb_p95_ms': query(client, a.project,
            'metric.type="loadbalancing.googleapis.com/https/total_latencies"', iv,
            A.ALIGN_DELTA, R.REDUCE_PERCENTILE_95),
    }
    cols['mysql_cpu_pct'] = {t: v * 100 for t, v in cols['mysql_cpu_pct'].items()}
    times = sorted(set().union(*cols.values()))
    out = os.path.join(a.result_dir, 'gcp_metrics.csv')
    with open(out, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['time', *cols])
        for t in times:
            w.writerow([t, *(round(cols[c].get(t, 0), 2) for c in cols)])
    print(f'Wrote {out} ({len(times)} rows)')


if __name__ == '__main__':
    main()
