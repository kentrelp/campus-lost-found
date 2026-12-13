# Sprint 2: Production Ready

Status: automated deployment verified in GitHub Actions run 49068618710, attempt 2. Sprint 3 release run 49071867915 also succeeded.

The workflow runs pytest, checks the release script, builds Docker and verifies container `/health` on every push and pull request. Only a push to main can run the deployment job, and it depends on passing tests. PRs have no cloud credentials. Production deployments are serialized without cancelling an in-flight release.

## One-time cloud configuration

Use Workload Identity Federation scoped to the exact GitHub repository **and main branch**. Set GitHub repository Actions variables `GCP_WORKLOAD_IDENTITY_PROVIDER` (full provider resource name) and `GCP_DEPLOY_SERVICE_ACCOUNT` (deployment service-account email). These are identifiers, not private keys. Do not upload service-account JSON keys.

The deployment identity needs Artifact Registry Writer on `cloud-run-source-deploy`, Cloud Run Developer on the existing campus service, and Service Account User on the existing campus runtime account. The federation principal needs Workload Identity User on the deployment identity. Restrict the provider to the numeric GitHub owner/repository IDs and `refs/heads/main`; obtain IDs from GitHub, never guess them. Enable IAM Credentials and Security Token Service APIs if needed.

The existing service must retain `APP_ENV=production`, its Cloud SQL connection, runtime identity and Secret Manager bindings for `SECRET_KEY` and `DATABASE_URL`. The pipeline changes only the image and revision traffic. It does not create a database or change database credentials.

## Safe rollout

`scripts/deploy.sh` captures the existing traffic allocation, deploys a candidate revision with no normal traffic, checks its tagged `/health`, then routes traffic to it. If promotion or production health fails, it attempts to restore the prior allocation and exits with failure. Failed rollback is reported for manual intervention. Temporary tags are removed. Schema migrations are not reversed; this pipeline is for backward-compatible changes.

`test_deploy.py` exercises the actual shell script with fake cloud commands: success, unhealthy candidate, failed traffic promotion and unhealthy production. These tests prove control flow, not cloud IAM or connectivity. Successful live Actions runs are linked in README.md.

## Review evidence required before closing the sprint

- Pull request and honest review notes; passing checks on the merged code.
- Successful deployment run, revision, URL and end-to-end manual checks.
- Confluence review: what was delivered versus planned, remaining issues.
- Retrospective: what worked, what failed, and one specific next-sprint improvement.
- Actual student time logs; estimates must be labelled as estimates.

Sprint 3 delivered category filtering and owner-only report editing with regression tests and form improvements. Instructor Jira access remains unresolved until the instructor confirms it.

References: [Google authentication action](https://github.com/google-github-actions/auth), [Cloud Run traffic and rollback](https://docs.cloud.google.com/run/docs/rollouts-rollbacks-traffic-migration).
