#!/usr/bin/env bash
# Build the api and frontend images on Cloud Build and push them to Artifact
# Registry, then pin the new tag in k8s/kustomization.yaml.
#
#   scripts/build-images.sh            # tag = <git sha>[-dirty]-<timestamp>
#   scripts/build-images.sh v1         # explicit tag
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PROJECT_ID="${PROJECT_ID:-$(gcloud config get-value project 2>/dev/null)}"
REGION="${REGION:-us-central1}"
BUILD_SA="storymap-functions-build@${PROJECT_ID}.iam.gserviceaccount.com"

if [ $# -ge 1 ]; then
  TAG="$1"
else
  SHA="$(git -C "$ROOT" rev-parse --short HEAD)"
  git -C "$ROOT" diff --quiet HEAD -- app || SHA="${SHA}-dirty"
  TAG="${SHA}-$(date +%Y%m%d%H%M)"
fi

SITE_URL="${SITE_URL:-http://$(gcloud compute addresses describe storymap-ip --global --project "$PROJECT_ID" --format='value(address)')}"

echo "Building tag ${TAG} in ${PROJECT_ID} (site ${SITE_URL})"
gcloud builds submit "$ROOT/app" \
  --project "$PROJECT_ID" \
  --region "$REGION" \
  --config "$ROOT/app/cloudbuild.yaml" \
  --service-account "projects/${PROJECT_ID}/serviceAccounts/${BUILD_SA}" \
  --substitutions "_TAG=${TAG},_SITE_URL=${SITE_URL}"

# Pin the tag so `kubectl apply -k k8s` deploys exactly these images.
for f in "$ROOT/k8s/kustomization.yaml" "$ROOT/k8s/jobs/kustomization.yaml"; do
  sed -i.bak -E "s/^(  +newTag: ).*/\1\"${TAG}\"/" "$f"
  rm -f "$f.bak"
done
echo "k8s/ now uses image tag ${TAG}. Deploy with: scripts/deploy.sh"
