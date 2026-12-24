# Field guide

For someone using this to find a fault, or changing it. The [README](../README.md) has the commands and [HOW_IT_WORKS.md](HOW_IT_WORKS.md) has the rules.

## What it is for

"The app can't reach the service" has at least four usual causes: the name doesn't resolve, a policy blocks the connection, the port is wrong, or the certificate has expired. The usual response is a throwaway pod and a few commands from memory. This does the same checks in the same order each time and leaves a report you can compare with yesterday's.

## The pieces

| Path | Responsibility |
| --- | --- |
| `app/netdiag/config.py` | Validating the check list |
| `app/netdiag/checks.py` | The four checks |
| `app/netdiag/sanitise.py` | Removing addresses and names |
| `app/netdiag/report.py` | Building the report and the Markdown |
| `app/netdiag/target.py` | The web server the connection checks use |
| `diagops/jobs.py` | Creating a Job, waiting for it, reading its exit code and log |
| `diagops/smoke.py` | Live tests of the exit codes and the schedule |
| `jobs/net-diag-once.yaml` | The one-off Job |
| `manifests/40-cronjob.yaml` | The scheduled one. A test keeps the two pod templates the same |

## Reading a report

Work down the list, since the shipped checks go from the bottom layer up.

- DNS fails: nothing after it means much. Look at CoreDNS and the DNS egress rule.
- DNS passes, TCP times out: usually a network policy, or a Service with no ready pods.
- TCP says `connection refused`: something answered, but nothing listens on that port.
- TCP passes, HTTP fails: the network is fine and the application isn't.

Two checks are meant to fail. "Unknown name does not resolve" catches a resolver that answers everything. "Undeclared port is closed" can't tell a policy from a missing port, only that the connection didn't open.

## When it goes wrong

| What you see | Cause | What to do |
| --- | --- | --- |
| `did not finish within 130 seconds` | Often `ErrImageNeverPull` | `kubectl -n net-diag get pods`, then `python -m diagops load` |
| `job ... has no finished container` | The deadline stopped the pod | Lower the timeouts, or run fewer checks |
| `configuration error: check 3: ...` | A bad entry in the list | Fix `10-checks.yaml` and run `deploy` |
| Every external check times out | The egress rule | Add the port to `net-diag-egress` |
| `not trusted: unable to get local issuer certificate` | Private CA | Mount its certificate and set `ca_file` |

To run it by hand without `diagops`:

```bash
kubectl --context kind-portfolio-lab create -f jobs/net-diag-once.yaml
kubectl --context kind-portfolio-lab -n net-diag logs -l app=net-diag --tail=-1
```

Use `create`, because the Job's name is generated and `apply` refuses that.

## Changing it

**Add a check.** Edit the ConfigMap, add an egress rule if it needs one, and run `deploy`.

**Change the schedule.** Edit `schedule` in `40-cronjob.yaml`. `smoke --cron` sets it to every minute for a short time and then puts back what it found. If you kill the command in the middle, run `deploy` to restore it.

**Add a type of check.** Write a function in `checks.py` that returns a status and a detail, register it in `CHECKS`, and describe its fields in `EXTRA` and `DEFAULTS` in `config.py`.
