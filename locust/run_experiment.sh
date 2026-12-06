#!/usr/bin/env bash
# Run one Locust experiment headless and save its results.
#
#   TARGET_HOST=http://34.144.254.45 LOCUST_PASSWORD=... \
#     ./run_experiment.sh e1-step step_load
#   USERS=200 DURATION=600 ./run_experiment.sh e3-cache-on constant
#
# Writes results/<name>/: locust_stats.csv, locust_stats_history.csv,
# locust_failures.csv, report.html and run.env (the parameters used).
set -euo pipefail
cd "$(dirname "$0")"

NAME="${1:?experiment name, e.g. e1-step}"
SHAPE="${2:?shape: step_load | constant | spike}"
: "${TARGET_HOST:?set TARGET_HOST, e.g. http://34.144.254.45}"
: "${LOCUST_PASSWORD:?set LOCUST_PASSWORD (password of the seeded users)}"
PROCESSES="${PROCESSES:-3}"   # worker processes; e2-standard-4 has 4 vCPUs

OUT="results/${NAME}"
mkdir -p "$OUT"
{
  echo "name=${NAME}"; echo "shape=${SHAPE}"; echo "host=${TARGET_HOST}"
  echo "started=$(date -u +%Y-%m-%dT%H:%M:%SZ)"; echo "processes=${PROCESSES}"
  env | grep -E '^(STEPS|STEP_SECONDS|SPAWN_RATE|USERS|DURATION|BASE|PEAK|BEFORE|SPIKE|AFTER|MEMBER_WEIGHT|LOCUST_USER_POOL)=' || true
} > "$OUT/run.env"

# Locust exits with 1 when any request failed; record that instead of
# letting `set -e` stop the script before the finish time is written.
set +e
locust -f "locustfile.py,shapes/${SHAPE}.py" \
  --headless --host "$TARGET_HOST" \
  --processes "$PROCESSES" \
  --csv "$OUT/locust" --csv-full-history \
  --html "$OUT/report.html" \
  --only-summary
STATUS=$?
set -e

echo "finished=$(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$OUT/run.env"
echo "locust_exit=${STATUS}  # 1 = some requests failed (see locust_failures.csv)" >> "$OUT/run.env"
echo "Results in $OUT"
