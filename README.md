# k8s-net-diag-jobs

Network checks that run inside a Kubernetes cluster as a Job, or every 15 minutes as a CronJob. They cover DNS, TCP and HTTP connections to a Service, and certificate expiry. The report comes out as JSON and Markdown, with addresses removed.

[Sample report](examples/report.md) · [Same report as JSON](examples/report.json) · [Field guide](docs/FIELD_GUIDE.md) · [How it works](docs/HOW_IT_WORKS.md) · [Build log](docs/BUILD_LOG.md) · [Licence](LICENSE)

Running from inside the cluster matters. A check from your laptop doesn't use the cluster's DNS and isn't subject to its network policies.

## Requirements

- Docker, kind and `kubectl`
- Python 3.10 or later, and PyYAML

## Quickstart

Run these from the repository root. The scripts expect a kind cluster called `portfolio-lab`; pass `--cluster NAME` before the command for another one.

```bash
python -m pip install -r requirements.txt
kind create cluster --name portfolio-lab
python -m diagops build
python -m diagops load
python -m diagops deploy
python -m diagops run --out reports
```

`run` starts one Job, prints the report, saves it to `reports/` and deletes the Job. To remove everything:

```bash
python -m diagops teardown
```

## Commands

| Command | What it does |
| --- | --- |
| `build` | Builds the image `k8s-net-diag:0.1.0` |
| `load` | Copies it into the kind node |
| `deploy` | Applies `manifests/`: the check list, a small web server to test against, network policies and the CronJob |
| `run` | Runs the checks once. `--out DIR` saves `report.json` and `report.md` |
| `smoke` | Tests that the Job's exit codes are right. `--cron` also waits for the CronJob to fire |
| `teardown` | Deletes the `net-diag` namespace |

`run` returns the Job's own result: 0 if nothing failed, 1 if a check failed. It returns 2 if the Job couldn't run or its check list was unusable.

## Check list

The checks are in the ConfigMap in `manifests/10-checks.yaml`:

```json
{"name": "Pod to service over HTTP", "type": "http", "host": "diag-target", "port": 8080}
```

| Type | Fields besides `name`, `type` and `host` | Passes when |
| --- | --- | --- |
| `dns` | none | The name resolves |
| `tcp` | `port` | A connection opens |
| `http` | `port`, `path` (`/`), `status` (200) | The response has that status |
| `tls` | `port` (443), `ca_file`, `warn_days` (30), `fail_days` (7) | The certificate is trusted and not close to expiry |

Any check can have a `timeout` in seconds (default 5) and `"expect": "fail"`, for something that should not work.

## Limits

- IPv4 and IPv6 addresses are hidden, but the check names you write are otherwise published as they are. Read a report before sharing it.
- A failed check doesn't alert anybody. The CronJob leaves a failed Job behind, and something else has to notice.
- `load` works with kind only.

## Tests

```bash
python -m pip install -r tests/requirements.txt
python -m pytest
```

These need no cluster. The [build log](docs/BUILD_LOG.md) says what was run live.
