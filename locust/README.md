# Locust load tests

Performance evaluation of the GKE deployment. Load is generated from
`locust-vm` in a separate project (`terraform/loadtest/`), so it does not take
CPU from the system under test and reaches it only through the public load
balancer, like real users.

## Files

| File | Purpose |
|---|---|
| `locustfile.py` | User behaviour: **Visitor** (70 %, anonymous: map, feed, timeline, story pages, comments, search, tags) and **Member** (30 %, logged in: personalised feed, likes, comments, notifications, profile, rare story publishing). Think time 2–6 s. Query parameters are randomised so the cache sees a realistic hit/miss mix. |
| `shapes/step_load.py` | E1: 25 → 50 → 100 → 200 → 300 → 400 users, 3 min each |
| `shapes/constant.py` | E2/E3: ramp to `USERS` (default 200), hold `DURATION` (600 s) |
| `shapes/spike.py` | E4 (optional): 50 → 300 → 50 users, HPA reaction time |
| `run_experiment.sh` | Runs Locust headless, writes `results/<name>/` |
| `collect_metrics.py` | Records api pods, HPA CPU, pod CPU/memory and nodes every 10 s (needs kubectl, runs on the system owner's machine) |
| `fetch_gcp_metrics.py` | After a run: mysql-vm CPU and load-balancer RPS/latency from Cloud Monitoring |
| `analysis/plot.py` | Charts and summary tables (`run` for one experiment, `compare` for A/B runs) |

## Variables

| | Independent (we set) | Dependent (we measure) |
|---|---|---|
| E1 Step load | concurrent users 25–400 | RPS, p50/p95/p99 latency, error %, api pods, pod/node CPU & memory, MySQL CPU |
| E2 HPA on/off | autoscaling (2–8 pods vs fixed 2), 200 users | same |
| E3 Cache on/off | Redis response cache (TTL 30 s vs off), 200 users | same, especially latency and MySQL CPU |

Controlled: same data set (`seed_loadtest`: 200 users, 2000 stories), same
user mix, same think time, same region (us-central1), rate limits raised.
E1 and E2 run **with the cache off**, so that requests reach Django and MySQL
and CPU-based autoscaling is visible; E3 isolates the effect of the cache.

## One-time setup

**System operator** (the project the app runs in, with `kubectl` access):

```bash
cd terraform && terraform apply && cd ..            # nodes + MySQL on
scripts/deploy.sh
scripts/seed-loadtest.sh                            # 200 users, 2000 stories
gcloud secrets versions access latest --secret loadtest-password   # share privately with the load-generator operator
```

**Load-generator operator** (a separate GCP project, so Locust does not share
CPU or quota with the system under test):

```bash
cd terraform/loadtest && terraform apply            # locust-vm
gcloud compute ssh locust-vm --zone us-central1-a --tunnel-through-iap
# on the VM:
git clone https://github.com/AysuKeskin/storymap-cloud-native && cd storymap-cloud-native/locust
pip3 install -r requirements.txt
export TARGET_HOST=http://<load-balancer IP> LOCUST_PASSWORD='<loadtest-password>'
```

## Running an experiment

Before each run the system operator sets the configuration and lets it settle
for 1 minute, then starts `collect_metrics.py` just before Locust is started; both use UTC
timestamps, so the files line up in the plots.

```bash
# system operator, every session
scripts/experiment-config.sh loadtest               # raise per-IP rate limits
```

| Experiment | System operator: configuration | Load generator: on locust-vm |
|---|---|---|
| E1 step | `experiment-config.sh cache off`, `hpa on` | `./run_experiment.sh e1-step step_load` (18 min) |
| E2 HPA on | `cache off`, `hpa on` | `USERS=200 ./run_experiment.sh e2-hpa-on constant` (10 min) |
| E2 HPA off | `cache off`, `hpa off` | `USERS=200 ./run_experiment.sh e2-hpa-off constant` |
| E3 cache on | `cache on`, `hpa on` | `USERS=200 ./run_experiment.sh e3-cache-on constant` |
| E3 cache off | `cache off`, `hpa on` | `USERS=200 ./run_experiment.sh e3-cache-off constant` |

```bash
# system operator, in parallel with each run (stop with Ctrl-C after Locust finishes)
cd locust && python collect_metrics.py results/<name>/metrics.csv
```

Between runs wait until the HPA is back at 2 pods (`kubectl -n storymap get hpa`,
about 2–5 minutes), so every run starts from the same state.

## Analysis

Copy the load generator's `results/<name>/` into the same folder as the metrics, then
(wait ~5 minutes after the run, Cloud Monitoring data arrives late):

```bash
pip install -r requirements.txt
python fetch_gcp_metrics.py results/e1-step
python analysis/plot.py run results/e1-step
python analysis/plot.py compare results/e2-hpa-on results/e2-hpa-off-r2 --start-min 2 \
  --labels "HPA on (2-8 pods)" "HPA off (2 pods)" --out results/e2-compare
python analysis/plot.py compare results/e3-cache-on results/e3-cache-off \
  --labels "cache on" "cache off" --out results/e3-compare
# E0: HPA limits, plotted from minute 2 (ramp-up hidden)
python analysis/plot.py compare results/e2-hpa-off-r2 results/e4-hpa-max4 \
  results/e2-hpa-on results/e5-hpa-max10 \
  --labels "fixed 2 (E2b)" "max 4 (E0a)" "max 8 (E2a)" "max 10 (E0b)" \
  --out results/e0-compare --start-min 2
```

Outputs: `timeseries.png`, `by_users.png`, `summary_by_users.csv`,
`endpoints.csv`, `compare.png`, `compare_summary.csv`.

At the end: `scripts/experiment-config.sh reset`, stop locust-vm, turn the
system off (`terraform apply -var gke_nodes_enabled=false -var mysql_running=false`).

## Lessons from the smoke tests (4 Dec)

Short runs from a laptop found three problems that would have distorted the
results; all are fixed in the manifests and settings:

1. **Rate limits behind the load balancer.** Django saw every request coming
   from the load balancer, so all visitors shared one 60/min limit. It now
   uses the client IP from `X-Forwarded-For` (`NUM_PROXIES=2`); limits are
   configurable (`THROTTLE_ANON/USER/LOGIN`) and raised for load tests,
   because one Locust VM is a single IP.
2. **Gunicorn sync workers and load-balancer keep-alive.** Idle keep-alive
   connections from the load balancer blocked sync workers ("WORKER TIMEOUT
   … no URI read"), queueing requests for 30 s (p99 33 s, 502s). Fixed with
   `gthread` workers and `--keep-alive 620` (longer than the LB's 600 s).
3. **Argon2 login memory.** Each password check needs ~100 MB; with 12
   threads per pod concurrent logins exceeded the 768Mi limit (OOMKilled,
   502s). Now 3 workers × 2 threads and a 1280Mi limit. A 15 s `preStop`
   delay also lets the load balancer drain pods before they stop.

After the fixes, a rollout restart of all API pods under 40 users produced
0 failures and no OOM kills.
