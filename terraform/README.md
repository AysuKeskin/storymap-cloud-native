# Terraform

Infrastructure as code for the system project (`terraform/`) and the separate
load-testing project (`terraform/loadtest/`).

## What it creates

| File | Resources |
|---|---|
| `apis.tf` | Required Google APIs |
| `network.tf` | VPC `storymap-vpc`, subnet with Pod/Service ranges and Private Google Access, Cloud Router + NAT, firewall (IAP SSH, MySQL from GKE only) |
| `gke.tf` | Zonal private GKE cluster `storymap-gke` with Workload Identity; node pool 2–3 × e2-standard-2 |
| `mysql_vm.tf` | `mysql-vm` (e2-medium, MySQL 8.0, private IP `10.10.0.10`), daily snapshots kept 7 days |
| `secrets.tf` | Secret Manager: `mysql-app-password`, `django-secret-key` (generated), `resend-api-key` (placeholder, set by hand) |
| `storage.tf` | Public-read media bucket `<project>-media`, private functions source bucket |
| `pubsub.tf` | Topic `email-events` |
| `registry.tf` | Artifact Registry `storymap`, global static IP `storymap-ip` for the Ingress |
| `iam.tf` | Service accounts for API pods (Workload Identity), functions runtime and build, node pool |
| `functions.tf` | Cloud Functions gen2 `send-email` (Pub/Sub trigger) and `make-thumbnail` (GCS trigger), built from `../functions/` |
| `budget.tf` | Billing budget with an e-mail alert at every 10 % of the trial credit |

vCPU budget (free trial allows 8 at a time): GKE 2–3 × 2 + mysql-vm 2 = 6–8.
Node upgrades use `max_surge = 0` so they never add a temporary 4th node.

## Prerequisites (once)

```bash
gcloud auth login
gcloud auth application-default login          # credentials Terraform uses
gcloud config set project cmpe-cloud-assignment

# Billing must be linked to the project, then create the state bucket:
gcloud storage buckets create gs://cmpe-cloud-assignment-tfstate \
  --location us-central1 --uniform-bucket-level-access --public-access-prevention
gcloud storage buckets update gs://cmpe-cloud-assignment-tfstate --versioning
```

## Deploy

```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars   # fill in billing_account
terraform init
terraform apply
```

The first apply takes about 15 minutes (GKE cluster and function builds).

If the budget already exists (it was created with gcloud for this project),
import it before the first apply instead of creating a duplicate:

```bash
terraform import google_billing_budget.trial \
  billingAccounts/<BILLING_ACCOUNT>/budgets/<BUDGET_ID>
```

### Resend API key

The `send-email` function drops messages until a real key is stored. Add it
without it ever entering Terraform state:

```bash
printf '%s' 're_...' | gcloud secrets versions add resend-api-key --data-file=-
# New function instances pick up the latest version; force it with:
gcloud run services update send-email --region us-central1 --update-labels=key-rotated=$(date +%s)
```

## Useful outputs

```bash
terraform output get_credentials      # kubectl setup command
terraform output registry             # image prefix for docker push
terraform output api_service_account  # for the Kubernetes service account annotation
```

## Saving money

The GKE nodes and mysql-vm are the main costs. Turn them off whenever the
system is not in use:

```bash
# Off: removes the node pool, stops mysql-vm (cluster, data and deployments stay)
terraform apply -var gke_nodes_enabled=false -var mysql_running=false

# On (3-5 minutes): pods that were deployed start again by themselves
terraform apply
```

While off, only the GKE control plane (covered by the free tier), disks,
the static IP and storage are billed. Resizing the node pool to 0 with gcloud
does not work reliably (GKE replaced the nodes instead), so use the variables.

At the end of the project: `terraform destroy`.

## Load-testing project (`loadtest/`)

Runs in a separate project and account from the system, with local state:

```bash
cd terraform/loadtest
cp terraform.tfvars.example terraform.tfvars   # set project_id
terraform init && terraform apply
terraform output ssh                           # SSH + Locust UI on localhost:8089
terraform output stop                          # stop the VM between experiments
```
