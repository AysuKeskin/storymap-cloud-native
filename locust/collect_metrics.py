"""
Record Kubernetes metrics every few seconds while a Locust experiment runs.

Runs on a machine with kubectl access to the cluster (not on locust-vm, which
is in another project). Start it right before the experiment, stop it with
Ctrl-C (or --duration) afterwards:

    python collect_metrics.py results/e1-step/metrics.csv --duration 1200

Columns: time, api ready replicas, HPA desired replicas, HPA CPU % of request,
CPU (millicores) and memory (MiB) summed over api / frontend / redis pods,
number of nodes, average node CPU %.
"""
import argparse
import csv
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

NS = 'storymap'


def sh(*args):
    out = subprocess.run(args, capture_output=True, text=True, timeout=30)
    return out.stdout if out.returncode == 0 else ''


def kubectl_json(*args):
    raw = sh('kubectl', '-n', NS, *args, '-o', 'json')
    return json.loads(raw) if raw else {}


def parse_cpu(v):
    return float(v[:-1]) if v.endswith('m') else float(v) * 1000


def parse_mem(v):
    units = {'Ki': 1 / 1024, 'Mi': 1, 'Gi': 1024}
    for u, f in units.items():
        if v.endswith(u):
            return float(v[:-2]) * f
    return float(v) / 2**20


def pod_usage():
    usage = {}
    for line in sh('kubectl', '-n', NS, 'top', 'pods', '--no-headers').splitlines():
        name, cpu, mem = line.split()[:3]
        app = name.rsplit('-', 2)[0]
        c, m = usage.get(app, (0.0, 0.0))
        usage[app] = (c + parse_cpu(cpu), m + parse_mem(mem))
    return usage


def node_usage():
    lines = sh('kubectl', 'top', 'nodes', '--no-headers').splitlines()
    pcts = [float(l.split()[2].rstrip('%')) for l in lines if l.split()[2].endswith('%')]
    return len(lines), (sum(pcts) / len(pcts) if pcts else 0.0)


def sample():
    dep = kubectl_json('get', 'deployment', 'api')
    hpa = kubectl_json('get', 'hpa', 'api')
    metrics = (hpa.get('status', {}).get('currentMetrics') or [{}])[0]
    hpa_cpu = metrics.get('resource', {}).get('current', {}).get('averageUtilization', '')
    usage = pod_usage()
    nodes, node_cpu = node_usage()
    row = {
        'time': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'api_replicas': dep.get('status', {}).get('readyReplicas', 0),
        'hpa_desired': hpa.get('status', {}).get('desiredReplicas', ''),
        'hpa_cpu_pct': hpa_cpu,
        'nodes': nodes,
        'node_cpu_pct': round(node_cpu, 1),
    }
    for app in ('api', 'frontend', 'redis'):
        c, m = usage.get(app, (0.0, 0.0))
        row[f'{app}_cpu_m'] = round(c)
        row[f'{app}_mem_mi'] = round(m)
    return row


def main():
    p = argparse.ArgumentParser()
    p.add_argument('out')
    p.add_argument('--interval', type=float, default=10)
    p.add_argument('--duration', type=float, default=0, help='seconds; 0 = until Ctrl-C')
    a = p.parse_args()
    os.makedirs(os.path.dirname(a.out) or '.', exist_ok=True)
    start = time.time()
    writer = None
    with open(a.out, 'w', newline='') as f:
        try:
            while not a.duration or time.time() - start < a.duration:
                t0 = time.time()
                row = sample()
                if writer is None:
                    writer = csv.DictWriter(f, fieldnames=list(row))
                    writer.writeheader()
                writer.writerow(row)
                f.flush()
                print(' '.join(f'{k}={v}' for k, v in row.items()), file=sys.stderr)
                time.sleep(max(0, a.interval - (time.time() - t0)))
        except KeyboardInterrupt:
            pass
    print(f'Wrote {a.out}', file=sys.stderr)


if __name__ == '__main__':
    main()
