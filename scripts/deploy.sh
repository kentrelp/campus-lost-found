#!/usr/bin/env bash
# AI-assisted deployment: stage without traffic; restore previous routing on failure.
set -Eeuo pipefail
: "${GCP_PROJECT:?}" "${GCP_REGION:?}" "${CLOUD_RUN_SERVICE:?}" "${IMAGE:?}"
run_args=(--project "$GCP_PROJECT" --region "$GCP_REGION" --quiet)
state=$(mktemp)
gcloud run services describe "$CLOUD_RUN_SERVICE" "${run_args[@]}" --format=json > "$state"
previous=$(python3 -c 'import json,sys; print(",".join("{}={}".format(t["revisionName"],t["percent"]) for t in json.load(open(sys.argv[1]))["status"]["traffic"] if t.get("percent",0)>0))' "$state")
test -n "$previous" || { echo 'No previous traffic allocation; manual review required.'; exit 1; }
tag="ci-${GITHUB_RUN_ID:-local}-${GITHUB_RUN_ATTEMPT:-1}"
promoting=0
cleanup() {
  code=$?
  trap - EXIT
  if (( code != 0 && promoting == 1 )); then
    echo 'Release verification failed; restoring previous traffic.'
    gcloud run services update-traffic "$CLOUD_RUN_SERVICE" "${run_args[@]}" --to-revisions "$previous" || echo 'ROLLBACK FAILED: manual intervention required.' >&2
  fi
  gcloud run services update-traffic "$CLOUD_RUN_SERVICE" "${run_args[@]}" --remove-tags "$tag" || echo 'Temporary tag cleanup failed.' >&2
  rm -f "$state"
  exit "$code"
}
trap cleanup EXIT
gcloud run deploy "$CLOUD_RUN_SERVICE" "${run_args[@]}" --image "$IMAGE" --no-traffic --tag "$tag"
gcloud run services describe "$CLOUD_RUN_SERVICE" "${run_args[@]}" --format=json > "$state"
candidate=$(python3 -c 'import json,sys; t=next(t for t in json.load(open(sys.argv[1]))["status"]["traffic"] if t.get("tag")==sys.argv[2]); print(t["url"])' "$state" "$tag")
revision=$(python3 -c 'import json,sys; t=next(t for t in json.load(open(sys.argv[1]))["status"]["traffic"] if t.get("tag")==sys.argv[2]); print(t["revisionName"])' "$state" "$tag")
health() {
  curl --fail --silent --show-error --retry 5 --retry-all-errors --retry-delay 2 --max-time 20 "$1/health" | python3 -c 'import json,sys; assert json.load(sys.stdin).get("status")=="ok"'
}
health "$candidate"
promoting=1
gcloud run services update-traffic "$CLOUD_RUN_SERVICE" "${run_args[@]}" --to-revisions "$revision=100"
url=$(gcloud run services describe "$CLOUD_RUN_SERVICE" "${run_args[@]}" --format='value(status.url)')
health "$url"
promoting=0
echo "Verified deployment: $revision at $url"
if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
  printf '## Deployment verified\nRevision: `%s`\n\nURL: %s\n\nPrevious traffic: `%s`\n' "$revision" "$url" "$previous" >> "$GITHUB_STEP_SUMMARY"
fi
