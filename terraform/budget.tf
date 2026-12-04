# Alerts at every 10 % of the free-trial credit. Credits are excluded,
# otherwise they cancel out the spend and no alert would ever fire.
# The budget was first created with gcloud and imported (see README).
resource "google_billing_budget" "trial" {
  billing_account = var.billing_account
  display_name    = "storymap-trial-credit"

  budget_filter {
    credit_types_treatment = "EXCLUDE_ALL_CREDITS"
    custom_period {
      start_date {
        year  = 2026
        month = 11
        day   = 1
      }
      end_date {
        year  = 2026
        month = 12
        day   = 31
      }
    }
  }

  amount {
    specified_amount {
      currency_code = var.budget_currency
      units         = tostring(var.budget_amount)
    }
  }

  dynamic "threshold_rules" {
    for_each = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
    content {
      threshold_percent = threshold_rules.value
      spend_basis       = "CURRENT_SPEND"
    }
  }

  depends_on = [google_project_service.services]
}
