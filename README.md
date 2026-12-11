# StoryMap – Cloud-Native on GCP

CMPE 48A (Cloud Computing) term project by **Aysu Keskin** and **Musa Kaan Güney**.

The project deploys **Local History Story Map**, a Django + React platform for
location-based community stories, as a cloud-native system on **Google Cloud
Platform**: containers on GKE with autoscaling, MySQL on a Compute Engine VM,
and Cloud Functions triggered by Cloud Storage and Pub/Sub. All
infrastructure is created with **Terraform**, and the system was evaluated
with **Locust** load tests.

> The application code is reused from our earlier software-engineering course
> project ([bounswe/bounswe2026group4](https://github.com/bounswe/bounswe2026group4)).
> Everything under `terraform/`, `k8s/`, `functions/`, `locust/`, `scripts/`
> and `docs/`, and the cloud-related changes in `app/`, are new work for this course.

| Deliverable | Where |
|---|---|
| Final report (architecture, deployment, experiments, cost) | [`docs/final/final-report.pdf`](docs/final/final-report.pdf) |
| Phase 1 report (design and cost estimate) | [`docs/phase1/phase1-report.pdf`](docs/phase1/phase1-report.pdf) |
| Presentation slides | [`docs/presentation/`](docs/presentation/) |
| Demo video (≤ 2 min) | [Google Drive](https://drive.google.com/file/d/18rQHLrE5SAOgNfHv_iMVpBfvWkDxTjkc/view?usp=sharing) |
| Infrastructure as code | [`terraform/`](terraform/) |
| Kubernetes manifests | [`k8s/`](k8s/) |
| Cloud Functions | [`functions/`](functions/) |
| Locust tests and analysis | [`locust/`](locust/) |

## Architecture

![Architecture](docs/final/architecture.png)

| Requirement | Implementation |
|---|---|
| Containerised workloads on Kubernetes | GKE (zonal, private nodes, 2–3 × e2-standard-2 with cluster autoscaler): `api` (Django + Gunicorn) with HPA 2–8 pods, `frontend` (nginx + React) with HPA 1–3 pods, `redis` cache, `migrate` Job |
| Virtual machines | `mysql-vm` (e2-medium, MySQL 8.0, private IP, daily snapshots) holds all application data; `locust-vm` (e2-standard-4) generates load from a separate project |
| Serverless functions | `make-thumbnail` (Cloud Storage finalize trigger) and `send-email` (Pub/Sub `email-events` trigger, sends via Resend) |
| Infrastructure as Code (bonus) | Terraform: VPC, Cloud NAT, firewall, GKE, VM, Secret Manager, buckets, Pub/Sub, functions, Artifact Registry, IAM, static IP, billing budget |

One external HTTP load balancer (GKE Ingress, static IP) routes `/api/*` to
the API and everything else to the frontend. The nodes and the VM have no
public IPs; Cloud NAT gives outbound access and Private Google Access lets
them reach Google APIs. Pods authenticate to Cloud Storage and Pub/Sub with
Workload Identity, so no service-account keys exist.

## Results at a glance

200 concurrent users, 2 nodes, steady state (details in the final report, Section 4):

| Experiment | p95 latency | Throughput | Errors |
|---|---|---|---|
| E0 – HPA max 4 / **8** / 10 pods | 950 / **340** / 540 ms | 51 / 53 / 53 req/s | ≤ 0.01 % |
| E2 – HPA on (2–8) vs. fixed 2 pods | 340 vs. 1,700 ms | 53 vs. 48 req/s | ≤ 0.01 % |
| E3 – Redis cache on vs. off | 140 vs. 290 ms | 54 vs. 54 req/s | ≤ 0.01 % |

E1 (step load 25 → 400 users): p95 stays below 400 ms up to 200 users;
the system saturates around 300 users (2 nodes at 91 % CPU, MySQL at 76 %)
without errors. Total spend: about **$23.5 of the $300** trial credit.

## Repository layout

```
app/          Application source (Django backend, React frontend, nginx), Dockerfiles,
              Cloud Build config (app/cloudbuild.yaml)
terraform/    System infrastructure; terraform/loadtest/ for the load-generator VM
k8s/          Kubernetes manifests (Kustomize); k8s/jobs/ for the migration Job
functions/    Cloud Functions source + unit tests
scripts/      build-images.sh, deploy.sh, seed-loadtest.sh, experiment-config.sh
locust/       locustfile, load shapes, run/metric scripts, analysis/plot.py
docs/         Phase 1 and final reports (LaTeX + PDF), architecture diagram,
              presentation slides, demo script
```

## Deploying to GCP

From an empty project to a running system takes about 30 minutes. Each folder
has its own README with more detail ([terraform](terraform/README.md),
[k8s](k8s/README.md), [functions](functions/README.md), [locust](locust/README.md)).

### Prerequisites

- A GCP project with billing linked. A free-trial account works: the system
  uses at most 8 vCPUs (3 nodes × 2 + VM 2).
- `gcloud` CLI with the `gke-gcloud-auth-plugin` component, `kubectl`,
  Terraform ≥ 1.6.
- Optional: a [Resend](https://resend.com) API key for real e-mail delivery.

```bash
gcloud auth login
gcloud auth application-default login     # credentials Terraform uses
gcloud config set project <PROJECT_ID>
export PATH="$(gcloud info --format='value(installation.sdk_root)')/bin:$PATH"   # auth plugin for kubectl
```

### 0. Use your own project ID (only if not `cmpe-cloud-assignment`)

These files contain our project ID, bucket name or IP. Replace them before
deploying:

| File | Value |
|---|---|
| `terraform/versions.tf` | state bucket `cmpe-cloud-assignment-tfstate` |
| `k8s/configmap.yaml` | `GS_BUCKET_NAME`, `GCP_PROJECT_ID` |
| `k8s/serviceaccount.yaml` | `storymap-api@<PROJECT_ID>.iam.gserviceaccount.com` |
| `k8s/kustomization.yaml`, `k8s/jobs/kustomization.yaml` | image path `us-central1-docker.pkg.dev/<PROJECT_ID>/storymap/...` |
| `k8s/configmap.yaml` | `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `FRONTEND_URL`: the static IP printed by Terraform in step 2 |

```bash
grep -rl cmpe-cloud-assignment terraform/versions.tf k8s | xargs sed -i.bak 's/cmpe-cloud-assignment/<PROJECT_ID>/g'
```

### 1. Terraform state bucket (once)

```bash
gcloud storage buckets create gs://<PROJECT_ID>-tfstate \
  --location us-central1 --uniform-bucket-level-access --public-access-prevention
gcloud storage buckets update gs://<PROJECT_ID>-tfstate --versioning
```

### 2. Infrastructure – Terraform

```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars   # set project_id and billing_account
terraform init
terraform apply                                # ~15 min: GKE cluster and function builds
terraform output                               # static IP, registry, kubectl command
cd ..
```

This enables the APIs and creates every resource of the system, including the
two Cloud Functions (built from `functions/`) and generated passwords in
Secret Manager. If the static IP differs from `34.144.254.45`, update the three
URL values in `k8s/configmap.yaml` (step 0).

Optional, for real e-mail (without a key `send-email` logs and drops messages):

```bash
printf '%s' 're_...' | gcloud secrets versions add resend-api-key --data-file=-
```

### 3. Container images – Cloud Build

```bash
scripts/build-images.sh
```

Builds `api` and `frontend` with Cloud Build, pushes them to Artifact Registry
and pins the new tag in `k8s/kustomization.yaml` and `k8s/jobs/kustomization.yaml`.

### 4. Kubernetes – deploy

```bash
scripts/deploy.sh
```

Gets cluster credentials, creates the `api-secrets` Secret from Secret Manager,
applies `kubectl apply -k k8s`, runs the migration Job, waits for the rollouts
and prints the URL. The load balancer needs 5–10 minutes the first time until
both backends are healthy.

### 5. Verify

```bash
IP=$(cd terraform && terraform output -raw ingress_ip)
curl -s -o /dev/null -w "%{http_code}\n" http://$IP/api/healthz/    # 200
kubectl -n storymap get pods,hpa                                     # api 2/2, frontend, redis Running
```

Open `http://<IP>/`, register or log in and publish a story with a JPEG.
`gs://<PROJECT_ID>-media/thumbnails/...` appears a few seconds later
(`gcloud functions logs read make-thumbnail --region us-central1`).

### Turning it off and on (cost)

```bash
cd terraform
terraform apply -var gke_nodes_enabled=false -var mysql_running=false   # off: node pool removed, VM stopped
terraform apply                                                         # on again in ~10 min
terraform destroy                                                       # remove everything at the end
```

While off, data, deployments and configuration stay; only disks, the static
IP and storage are billed. We turned the system off after every work session;
this is why the actual cost was about a tenth of the always-on estimate.

## Reproducing the load tests

Load is generated from a separate project so that it uses neither the system's
vCPUs nor its CPU. Full instructions: [`locust/README.md`](locust/README.md).

```bash
# System owner
scripts/seed-loadtest.sh                         # 200 users, 2,000 stories
scripts/experiment-config.sh loadtest            # raise per-IP rate limits (one VM = one IP)
gcloud secrets versions access latest --secret loadtest-password   # give to the load-test owner

# Load-test owner, in the other project
cd terraform/loadtest && cp terraform.tfvars.example terraform.tfvars && terraform apply
# on locust-vm:
git clone https://github.com/AysuKeskin/storymap-cloud-native && cd storymap-cloud-native/locust
pip3 install -r requirements.txt
export TARGET_HOST=http://<IP> LOCUST_PASSWORD='<password>' PROCESSES=1
USERS=200 ./run_experiment.sh e2-hpa-on constant
```

| Run | System configuration (`scripts/experiment-config.sh`) | Locust |
|---|---|---|
| E0a / E0b | `cache off`, `hpa max 4` / `hpa max 10` | `USERS=200 ./run_experiment.sh <name> constant` |
| E1 | `cache off`, `hpa on` | `./run_experiment.sh e1-step step_load` (18 min) |
| E2a / E2b | `cache off`, `hpa on` / `hpa off` | `USERS=200 ./run_experiment.sh <name> constant` |
| E3a / E3b | `cache on` / `cache off`, `hpa on` | `USERS=200 ./run_experiment.sh <name> constant` |

Run `locust/collect_metrics.py` on the system owner's machine during each run,
then `fetch_gcp_metrics.py` and `analysis/plot.py` (see `locust/README.md`).
Before each run, check that the API is back at 2 pods and that the cluster has
2 nodes; we fixed the node pool at 2 during experiments with
`terraform apply -var node_count_max=2`. Finally `scripts/experiment-config.sh reset`.

## Running the application locally

```bash
cd app
cp .env.example .env      # fill in SECRET_KEY, DB_PASSWORD, DB_ROOT_PASSWORD, NOMINATIM_CONTACT_EMAIL
docker compose up --build
```

| Service | URL |
|---|---|
| API | http://localhost:8000 |
| Frontend | http://localhost:5173 |
| Mailpit inbox | http://localhost:8025 |

Tests: backend `cd app/backend && pytest`; functions
`cd functions/<name> && python -m pytest`.

## Status

- [x] Phase 1 – team, application, tentative architecture, cost estimate
- [x] Cloud-native app changes (GCS media, Redis cache, Pub/Sub e-mail, `/api/` prefix, health check)
- [x] Terraform infrastructure (system project + load-test VM)
- [x] Kubernetes manifests and deploy scripts
- [x] Cloud Functions (`make-thumbnail`, `send-email`)
- [x] Locust experiments E0–E3 and final report
- [x] Demo video
