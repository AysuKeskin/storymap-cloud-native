#!/usr/bin/env bash
# Switch the system under test between experiment configurations.
#
#   scripts/experiment-config.sh loadtest      # raise rate limits for Locust (one VM = one IP)
#   scripts/experiment-config.sh cache off     # STORY_CACHE_TTL=0
#   scripts/experiment-config.sh cache on      # STORY_CACHE_TTL=30
#   scripts/experiment-config.sh hpa off       # api fixed at 2 pods
#   scripts/experiment-config.sh hpa on        # HPA 2-8 pods at 60 % CPU (repo version)
#   scripts/experiment-config.sh hpa max 4     # tuning: HPA upper bound (default 8)
#   scripts/experiment-config.sh hpa target 80 # tuning: HPA CPU target in % (default 60)
#   scripts/experiment-config.sh reset         # production settings, HPA on, cache on
#   scripts/experiment-config.sh show
#
# ConfigMap changes need a restart of the api pods, which this script does and
# waits for. Let the system settle ~1 minute before starting Locust.
set -euo pipefail
export PATH="$(gcloud info --format='value(installation.sdk_root)')/bin:$PATH"
NS=storymap
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

set_config() {
  kubectl -n "$NS" patch configmap api-config --type merge -p "{\"data\":{$1}}"
  kubectl -n "$NS" rollout restart deployment/api
  kubectl -n "$NS" rollout status deployment/api --timeout=300s
}

case "${1:-show}" in
  loadtest) set_config '"THROTTLE_ANON":"100000/minute","THROTTLE_USER":"100000/minute","THROTTLE_LOGIN":"100000/minute"' ;;
  cache)
    case "${2:?on|off}" in
      on)  set_config '"STORY_CACHE_TTL":"30"' ;;
      off) set_config '"STORY_CACHE_TTL":"0"' ;;
    esac
    kubectl -n "$NS" exec deploy/redis -- redis-cli FLUSHALL ;;
  hpa)
    case "${2:?on|off|max N|target P}" in
      on)  kubectl -n "$NS" apply -f "$ROOT/k8s/api-hpa.yaml" ;;
      off) kubectl -n "$NS" delete hpa api --ignore-not-found
           kubectl -n "$NS" scale deployment/api --replicas=2
           kubectl -n "$NS" rollout status deployment/api --timeout=300s ;;
      # Tuning experiments start from the repo HPA and change one field.
      max) N="${3:?max replicas, e.g. 4}"
           kubectl -n "$NS" apply -f "$ROOT/k8s/api-hpa.yaml"
           kubectl -n "$NS" patch hpa api --type merge -p "{\"spec\":{\"maxReplicas\":${N}}}" ;;
      target) T="${3:?CPU target in percent, e.g. 80}"
           kubectl -n "$NS" apply -f "$ROOT/k8s/api-hpa.yaml"
           kubectl -n "$NS" patch hpa api --type json \
             -p "[{\"op\":\"replace\",\"path\":\"/spec/metrics/0/resource/target/averageUtilization\",\"value\":${T}}]" ;;
      *) echo "hpa: on | off | max N | target P" >&2; exit 1 ;;
    esac ;;
  reset)
    kubectl apply -k "$ROOT/k8s"           # ConfigMap and HPA back to the repo version
    kubectl -n "$NS" rollout restart deployment/api
    kubectl -n "$NS" rollout status deployment/api --timeout=300s ;;
  show) ;;
  *) echo "unknown option: $1" >&2; exit 1 ;;
esac

echo "--- current settings"
kubectl -n "$NS" get configmap api-config \
  -o jsonpath='{"cache TTL: "}{.data.STORY_CACHE_TTL}{"   anon limit: "}{.data.THROTTLE_ANON}{"   user limit: "}{.data.THROTTLE_USER}{"   login limit: "}{.data.THROTTLE_LOGIN}{"\n"}'
kubectl -n "$NS" get hpa api 2>/dev/null || echo "HPA: off"
kubectl -n "$NS" get deployment api -o jsonpath='{"api replicas: "}{.status.readyReplicas}{"\n"}'
