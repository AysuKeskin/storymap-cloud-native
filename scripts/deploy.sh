#!/usr/bin/env bash
# Deploy the application to GKE.
#   1. kubectl credentials for the cluster
#   2. api-secrets Secret from Secret Manager (values never touch the repo)
#   3. kubectl apply -k k8s   (config, Redis, API, frontend, HPAs, Ingress)
#   4. migrate Job, waited for
#   5. wait for the rollouts
# Prerequisites: terraform apply (nodes on), scripts/build-images.sh.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PROJECT_ID="${PROJECT_ID:-$(gcloud config get-value project 2>/dev/null)}"
ZONE="${ZONE:-us-central1-a}"
NS=storymap

# kubectl needs gke-gcloud-auth-plugin, which ships in the SDK's bin directory.
export PATH="$(gcloud info --format='value(installation.sdk_root)')/bin:$PATH"

gcloud container clusters get-credentials storymap-gke --zone "$ZONE" --project "$PROJECT_ID"

secret() { gcloud secrets versions access latest --secret "$1" --project "$PROJECT_ID"; }

kubectl apply -f "$ROOT/k8s/namespace.yaml"
kubectl -n "$NS" create secret generic api-secrets \
  --from-literal=SECRET_KEY="$(secret django-secret-key)" \
  --from-literal=DB_PASSWORD="$(secret mysql-app-password)" \
  --dry-run=client -o yaml | kubectl apply -f -

kubectl apply -k "$ROOT/k8s"

echo "Running migrations..."
kubectl -n "$NS" delete job migrate --ignore-not-found --wait=true
kubectl apply -k "$ROOT/k8s/jobs"
if ! kubectl -n "$NS" wait --for=condition=complete job/migrate --timeout=600s; then
  kubectl -n "$NS" logs job/migrate --tail=50 || true
  echo "Migration failed" >&2
  exit 1
fi
kubectl -n "$NS" logs job/migrate --tail=5

for d in redis api frontend; do
  kubectl -n "$NS" rollout status deployment/"$d" --timeout=300s
done

IP="$(gcloud compute addresses describe storymap-ip --global --project "$PROJECT_ID" --format='value(address)')"
echo
echo "Deployed. The load balancer may need 5-10 minutes after the first deploy."
echo "  Frontend: http://${IP}/"
echo "  API:      http://${IP}/api/healthz/"
