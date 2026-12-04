#!/usr/bin/env bash
# Load the Locust test data into the running system (needs nodes on).
#   scripts/seed-loadtest.sh                  # 200 users, 2000 stories
#   scripts/seed-loadtest.sh --users 300 --stories 3000
#   scripts/seed-loadtest.sh --clear          # remove load-test data
# The users' password is the Secret Manager secret `loadtest-password`;
# Locust needs the same value in LOCUST_PASSWORD.
set -euo pipefail
export PATH="$(gcloud info --format='value(installation.sdk_root)')/bin:$PATH"
PROJECT_ID="${PROJECT_ID:-$(gcloud config get-value project 2>/dev/null)}"

if [ "${1:-}" = "--clear" ]; then
  kubectl -n storymap exec deploy/api -- python manage.py seed_loadtest --clear
else
  PW="$(gcloud secrets versions access latest --secret loadtest-password --project "$PROJECT_ID")"
  kubectl -n storymap exec deploy/api -- python manage.py seed_loadtest --password "$PW" "$@"
fi
