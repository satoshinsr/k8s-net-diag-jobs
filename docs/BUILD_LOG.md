# Build log

Initial release, December 2026.

## Test environment

Windows 11 with Docker Desktop (engine 29.10.2), kind v0.33.0, kubectl v1.36.1 and Python 3.14.6. The cluster was one kind node running Kubernetes v1.37.0.

## What was run

Offline:

- `python -m pytest`: 75 passed, 0 skipped, 0 failed. The TLS tests use real local servers with certificates made for the test: valid, close to expiry, expired, wrong name and unknown issuer.
- kubeconform in strict mode, with the Kubernetes 1.36.0 schemas: 9 valid, 0 invalid, 0 skipped. That is one minor version behind the cluster. The one-off Job was given a fixed name for this check.

Against the live cluster:

- `build`, `load` and `deploy` ran as documented.
- `run`: 7 checks passed, with no warnings or failures. [examples/report.md](../examples/report.md) and [examples/report.json](../examples/report.json) are that report, unedited.
- `smoke --cron`: 4 passed, 0 failed. The Job exited with 0 for the shipped list, 1 for a list with a failing check, and 2 for a list that wasn't JSON. The CronJob fired and its Job exited with 0. For this the schedule was changed to every minute and then put back.
- `teardown` deleted the namespace and everything in it.

## What was not run

- Certificate warnings and failures on the cluster. The only live certificate had 364 days left, so those paths are covered by the offline tests.
- The CronJob at its real 15-minute interval.
- Checks against hosts outside the cluster.
- IPv6 clusters, clusters other than kind, and Linux or macOS hosts.

## Decisions

- The image uses only Python's standard library. There is nothing to patch besides the base image, which follows `3.12-alpine`.
- The report goes to the pod log, not a volume. That avoids storage and extra permissions, at the cost of losing old reports with the Job.
- Sanitising is always on. There is no option to turn it off.
