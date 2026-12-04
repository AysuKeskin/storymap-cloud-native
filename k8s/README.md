# Kubernetes manifests

Deployed to the GKE cluster created by Terraform, in namespace `storymap`,
with Kustomize (`kubectl apply -k k8s`).

| File | Objects |
|---|---|
| `namespace.yaml` | Namespace `storymap` |
| `serviceaccount.yaml` | KSA `api`, bound to the `storymap-api` Google service account (Workload Identity) |
| `configmap.yaml` | `api-config`: non-secret settings (DB host, bucket, Redis, Pub/Sub, `/api/` prefix, rate limits, cache TTL) |
| `redis.yaml` | Redis 7 Deployment + Service (cache only, 200 MB LRU, no persistence) |
| `api.yaml` | Django/Gunicorn Deployment (3 gthread workers × 2 threads per pod, requests 250m CPU / 512Mi, limit 1 CPU / 1280Mi, 15 s preStop drain) and Service |
| `api-hpa.yaml` | HPA for the API: 2–8 pods at 60 % CPU (separate file so experiments can switch it off) |
| `frontend.yaml` | nginx + React build Deployment, Service, HPA 1–3 pods at 60 % CPU |
| `ingress.yaml` | External HTTP load balancer on static IP `storymap-ip`: `/api/*` → api, everything else → frontend; BackendConfigs with health checks |
| `jobs/migrate-job.yaml` | `manage.py migrate`, run once per deploy |

The `api-secrets` Secret (`SECRET_KEY`, `DB_PASSWORD`) is not in the repo:
`scripts/deploy.sh` creates it from Secret Manager.

## Deploy

```bash
# 1. Infrastructure on (see terraform/README.md)
cd terraform && terraform apply && cd ..

# 2. Build the images on Cloud Build and pin the tag in k8s/kustomization.yaml
scripts/build-images.sh

# 3. Secret, manifests, migrations, wait for rollouts
scripts/deploy.sh
```

The first deploy needs 5–10 minutes until the load balancer reports both
backends healthy. Then:

- Frontend: `http://<ingress_ip>/`
- API health: `http://<ingress_ip>/api/healthz/`

## Useful commands

```bash
export PATH="$(gcloud info --format='value(installation.sdk_root)')/bin:$PATH"  # gke-gcloud-auth-plugin
kubectl -n storymap get pods,hpa
kubectl -n storymap get ingress storymap \
  -o jsonpath='{.metadata.annotations.ingress\.kubernetes\.io/backends}'
kubectl -n storymap logs deploy/api --tail=50
kubectl -n storymap top pods

# Change a setting (e.g. cache off for an experiment) and restart the API
kubectl -n storymap patch configmap api-config -p '{"data":{"STORY_CACHE_TTL":"0"}}'
kubectl -n storymap rollout restart deployment/api
```

## Notes

- Rate limits are per client IP. Behind the load balancer the client IP is
  taken from `X-Forwarded-For` (`NUM_PROXIES=2`). Locust runs from a single
  VM, so `THROTTLE_ANON` / `THROTTLE_USER` must be raised for load tests.
- `kubernetes.io/ingress.class: gce` prints a deprecation warning but is
  still the documented way to select the GKE external load balancer.
