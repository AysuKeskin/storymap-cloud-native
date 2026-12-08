"""
Charts and summary tables for the Locust experiments.

Single run (E1 step load, or any run):
    python analysis/plot.py run results/e1-step
Comparison of runs with the same load (E2 HPA on/off, E3 cache on/off):
    python analysis/plot.py compare results/e3-cache-on results/e3-cache-off \
        --labels "cache on" "cache off" --out results/e3-compare

Inputs per result directory (written by run_experiment.sh):
    locust_stats_history.csv   Locust --csv-full-history time series
    locust_stats.csv           Locust per-endpoint totals
    metrics.csv                collect_metrics.py (optional)
    gcp_metrics.csv            fetch_gcp_metrics.py (optional)
Outputs: PNG charts and summary CSVs in the result (or --out) directory.
"""
import argparse
import os

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

plt.rcParams.update({'figure.dpi': 130, 'axes.grid': True, 'grid.alpha': 0.3,
                     'axes.spines.top': False, 'axes.spines.right': False})


def load(result_dir):
    h = pd.read_csv(os.path.join(result_dir, 'locust_stats_history.csv'))
    h = h[h['Name'] == 'Aggregated'].copy()
    h['t'] = pd.to_datetime(h['Timestamp'], unit='s', utc=True)
    h['elapsed_min'] = (h['t'] - h['t'].iloc[0]).dt.total_seconds() / 60
    for col in ('50%', '95%', '99%'):
        h[col] = pd.to_numeric(h[col], errors='coerce')
    h['fail_pct'] = (100 * h['Failures/s'] / h['Requests/s']).where(h['Requests/s'] > 0, 0)

    m = None
    path = os.path.join(result_dir, 'metrics.csv')
    if os.path.exists(path):
        m = pd.read_csv(path)
        m['t'] = pd.to_datetime(m['time'], utc=True)
        m['elapsed_min'] = (m['t'] - h['t'].iloc[0]).dt.total_seconds() / 60
        m = m[(m['elapsed_min'] >= 0) & (m['elapsed_min'] <= h['elapsed_min'].max())]

    g = None
    path = os.path.join(result_dir, 'gcp_metrics.csv')
    if os.path.exists(path):
        g = pd.read_csv(path)
        g['t'] = pd.to_datetime(g['time'], utc=True)
        g['elapsed_min'] = (g['t'] - h['t'].iloc[0]).dt.total_seconds() / 60
        g = g[(g['elapsed_min'] >= 0) & (g['elapsed_min'] <= h['elapsed_min'].max())]
    return h, m, g


def plot_run(result_dir):
    h, m, g = load(result_dir)
    panels = 4 if m is not None else 3
    fig, ax = plt.subplots(panels, 1, figsize=(10, 2.6 * panels), sharex=True)

    l1 = ax[0].plot(h['elapsed_min'], h['Requests/s'], color='#1a73e8',
                    label='Requests/s handled (left axis)')
    ax[0].set_ylabel('Requests/s', color='#1a73e8')
    tw = ax[0].twinx()
    # Hide the drop to 0 users when Locust stops, it is not part of the load.
    users = h[~((h['User Count'] == 0) & (h['elapsed_min'] > 1))]
    l2 = tw.plot(users['elapsed_min'], users['User Count'], color='#5f6368', ls='--',
                 label='Simulated users (right axis)')
    tw.set_ylabel('Users', color='#5f6368')
    tw.set_ylim(bottom=0)
    ax[0].legend(l1 + l2, [ln.get_label() for ln in l1 + l2], loc='upper left')
    ax[0].set_title('Throughput and load')

    for col, c in (('50%', '#34a853'), ('95%', '#fbbc04'), ('99%', '#ea4335')):
        ax[1].plot(h['elapsed_min'], h[col], color=c, label=f'p{col[:-1]}')
    ax[1].set_ylabel('Latency (ms)')
    ax[1].set_ylim(bottom=0)
    ax[1].legend(loc='upper left')
    ax[1].set_title('Response time percentiles')

    ax[2].plot(h['elapsed_min'], h['fail_pct'], color='#ea4335')
    ax[2].set_ylabel('Errors (%)')
    ax[2].set_ylim(0, max(1, h['fail_pct'].max() * 1.1))
    ax[2].set_title('Error rate')

    if m is not None:
        ax[3].step(m['elapsed_min'], m['api_replicas'], where='post', color='#1a73e8', label='api pods')
        ax[3].step(m['elapsed_min'], m['nodes'], where='post', color='#5f6368', ls='--', lw=2.5,
                   alpha=0.6, label='nodes')
        ax[3].set_ylabel('Count')
        # Extra headroom so the legend sits above the lines.
        ax[3].set_ylim(0, (max(m['api_replicas'].max(), m['nodes'].max()) + 1) * 1.45)
        ax[3].yaxis.get_major_locator().set_params(integer=True)
        tw = ax[3].twinx()
        cpu = pd.to_numeric(m['hpa_cpu_pct'], errors='coerce')
        tw.plot(m['elapsed_min'], cpu, color='#fbbc04', label='api CPU (% of request, right axis)')
        tw.set_ylim(0, max(cpu.max(), 60) * 1.45)
        tw.axhline(60, color='#fbbc04', ls='--', lw=0.8, label='HPA target (60 %)')
        tw.set_ylabel('CPU % of request')
        h1, n1 = ax[3].get_legend_handles_labels()
        h2, n2 = tw.get_legend_handles_labels()
        ax[3].legend(h1 + h2, n1 + n2, loc='upper left', ncol=2)
        ax[3].set_title('Autoscaling (HPA target 60 %)')
    ax[-1].set_xlabel('Minutes since start')
    fig.tight_layout()
    out = os.path.join(result_dir, 'timeseries.png')
    fig.savefig(out)
    print('wrote', out)

    summarise_steps(result_dir, h, m, g)
    endpoint_table(result_dir)


def planned_levels(result_dir):
    """User levels of the run (STEPS or USERS in run.env), or None if unknown."""
    path = os.path.join(result_dir, 'run.env')
    if not os.path.exists(path):
        return None
    env = dict(line.strip().split('=', 1) for line in open(path) if '=' in line)
    if env.get('STEPS'):
        return {int(x) for x in env['STEPS'].split(',')}
    if env.get('USERS'):
        return {int(env['USERS'])}
    if env.get('shape') == 'step_load':
        return {25, 50, 100, 200, 300, 400}  # step_load.py default
    if env.get('shape') == 'constant':
        return {200}                          # constant.py default
    return None


def summarise_steps(result_dir, h, m, g):
    """Per user level: steady-state averages (first 30 s, or 1/4 of a short level, skipped)."""
    levels = planned_levels(result_dir)
    rows = []
    for users, grp in h.groupby('User Count'):
        # Skip 0 and the transient counts passed through while ramping up.
        if users == 0 or (levels and users not in levels) or (not levels and len(grp) < 5):
            continue
        span = grp['elapsed_min'].max() - grp['elapsed_min'].min()
        steady = grp[grp['elapsed_min'] >= grp['elapsed_min'].min() + min(0.5, span / 4)]
        if steady.empty:
            continue
        row = {'users': users, 'rps': steady['Requests/s'].mean(),
               'p50_ms': steady['50%'].median(), 'p95_ms': steady['95%'].median(),
               'p99_ms': steady['99%'].median(), 'error_pct': steady['fail_pct'].mean()}
        lo, hi = steady['t'].min(), steady['t'].max()
        if m is not None:
            mm = m[(m['t'] >= lo) & (m['t'] <= hi)]
            row.update(api_pods=mm['api_replicas'].max(), nodes=mm['nodes'].max(),
                       api_cpu_m=mm['api_cpu_m'].mean(), api_mem_mi=mm['api_mem_mi'].mean(),
                       node_cpu_pct=mm['node_cpu_pct'].mean())
        if g is not None:
            gg = g[(g['t'] >= lo) & (g['t'] <= hi)]
            row.update(mysql_cpu_pct=gg['mysql_cpu_pct'].mean())
        rows.append(row)
    s = pd.DataFrame(rows).round(1)
    s.to_csv(os.path.join(result_dir, 'summary_by_users.csv'), index=False)
    print(s.to_string(index=False))
    if len(s) < 2:
        return
    fig, ax = plt.subplots(1, 3, figsize=(13, 3.6))
    ax[0].plot(s['users'], s['rps'], 'o-', color='#1a73e8'); ax[0].set_title('Throughput')
    ax[0].set_ylabel('Requests/s')
    ax[1].plot(s['users'], s['p50_ms'], 'o-', color='#34a853', label='p50')
    ax[1].plot(s['users'], s['p95_ms'], 'o-', color='#fbbc04', label='p95')
    ax[1].set_title('Latency'); ax[1].set_ylabel('ms'); ax[1].legend()
    if 'api_pods' in s:
        ax[2].bar(s['users'].astype(str), s['api_pods'], color='#1a73e8', alpha=0.8)
        ax[2].set_title('api pods (max)'); ax[2].set_ylabel('pods')
    ax[0].set_ylim(bottom=0)
    ax[1].set_ylim(bottom=0)
    ax[2].yaxis.get_major_locator().set_params(integer=True)
    for a in ax:
        a.set_xlabel('Concurrent users')
    fig.tight_layout()
    out = os.path.join(result_dir, 'by_users.png')
    fig.savefig(out)
    print('wrote', out)


def endpoint_table(result_dir):
    path = os.path.join(result_dir, 'locust_stats.csv')
    if not os.path.exists(path):
        return
    st = pd.read_csv(path)
    cols = ['Type', 'Name', 'Request Count', 'Failure Count', 'Median Response Time',
            '95%', '99%', 'Requests/s']
    st = st[[c for c in cols if c in st]].sort_values('Request Count', ascending=False)
    st.to_csv(os.path.join(result_dir, 'endpoints.csv'), index=False)


def compare(dirs, labels, out, start_min=0.0):
    os.makedirs(out, exist_ok=True)
    fig, ax = plt.subplots(3, 1, figsize=(10, 8), sharex=True)
    colors = ['#1a73e8', '#ea4335', '#34a853', '#fbbc04']
    rows = []
    for d, label, c in zip(dirs, labels, colors):
        h, m, g = load(d)
        hp = h[h['elapsed_min'] >= start_min]  # --start-min: plot the steady state only
        ax[0].plot(hp['elapsed_min'], hp['95%'], color=c, label=label)
        ax[1].plot(hp['elapsed_min'], hp['Requests/s'], color=c, label=label)
        if m is not None:
            mp = m[m['elapsed_min'] >= start_min]
            ax[2].step(mp['elapsed_min'], mp['api_replicas'], where='post', color=c, label=label)
        steady = h[h['elapsed_min'] >= min(2, h['elapsed_min'].max() / 5)]  # skip ramp-up
        row = {'run': label, 'rps': steady['Requests/s'].mean(), 'p50_ms': steady['50%'].median(),
               'p95_ms': steady['95%'].median(), 'p99_ms': steady['99%'].median(),
               'error_pct': steady['fail_pct'].mean()}
        if m is not None:
            row.update(api_pods_max=m['api_replicas'].max(), api_cpu_m=m['api_cpu_m'].mean())
        if g is not None:
            row.update(mysql_cpu_pct=g['mysql_cpu_pct'].mean())
        rows.append(row)
    suffix = f' (from minute {start_min:g})' if start_min else ''
    ax[0].set_ylabel('p95 latency (ms)'); ax[0].set_title('p95 response time' + suffix)
    ax[1].set_ylabel('Requests/s'); ax[1].set_title('Throughput')
    ax[2].set_ylabel('api pods'); ax[2].set_title('api replicas')
    ax[2].set_xlabel('Minutes since start')
    for a in ax:
        a.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(out, 'compare.png'))
    s = pd.DataFrame(rows).round(1)
    s.to_csv(os.path.join(out, 'compare_summary.csv'), index=False)
    print(s.to_string(index=False))
    print('wrote', os.path.join(out, 'compare.png'))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest='cmd', required=True)
    r = sub.add_parser('run'); r.add_argument('dir')
    c = sub.add_parser('compare'); c.add_argument('dirs', nargs='+')
    c.add_argument('--labels', nargs='+'); c.add_argument('--out', required=True)
    c.add_argument('--start-min', type=float, default=0.0,
                   help='plot only from this minute on (e.g. 2 to hide the ramp-up)')
    a = p.parse_args()
    if a.cmd == 'run':
        plot_run(a.dir)
    else:
        compare(a.dirs, a.labels or [os.path.basename(d) for d in a.dirs], a.out, a.start_min)
