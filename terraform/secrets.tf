# Generated secrets. Their values are stored in Terraform state, which lives in
# a private, versioned bucket. Kubernetes reads them from Secret Manager.
resource "random_password" "mysql_app" {
  length  = 32
  special = false
}

# Shared password of the seeded load-test users (manage.py seed_loadtest).
resource "random_password" "loadtest" {
  length  = 24
  special = false
}

resource "random_password" "django_secret_key" {
  length           = 50
  override_special = "!#%*-_=+"
}

locals {
  generated_secrets = {
    "mysql-app-password" = random_password.mysql_app.result
    "django-secret-key"  = random_password.django_secret_key.result
    "loadtest-password"  = random_password.loadtest.result
  }
}

resource "google_secret_manager_secret" "generated" {
  for_each  = local.generated_secrets
  secret_id = each.key

  replication {
    auto {}
  }

  depends_on = [google_project_service.services]
}

resource "google_secret_manager_secret_version" "generated" {
  for_each    = local.generated_secrets
  secret      = google_secret_manager_secret.generated[each.key].id
  secret_data = each.value
}

# Resend API key for the send-email function. Terraform creates the secret
# with a placeholder so the function can deploy; the real key is added by
# hand and never enters Terraform state:
#   printf '%s' 're_...' | gcloud secrets versions add resend-api-key --data-file=-
resource "google_secret_manager_secret" "resend_api_key" {
  secret_id = "resend-api-key"

  replication {
    auto {}
  }

  depends_on = [google_project_service.services]
}

resource "google_secret_manager_secret_version" "resend_placeholder" {
  secret      = google_secret_manager_secret.resend_api_key.id
  secret_data = "PLACEHOLDER"

  lifecycle {
    ignore_changes = [secret_data, enabled]
  }
}
