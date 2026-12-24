# How it works

A reference to the rules. The [field guide](FIELD_GUIDE.md) covers running and changing them.

## One run

1. The Job mounts `net-diag-checks` at `/etc/net-diag` and the cluster's public CA certificate at `/etc/cluster-ca`.
2. `app/netdiag/config.py` validates the whole list first. One bad entry stops the run with exit code 2, before any check starts.
3. The checks run one after another in the order given.
4. The report is sanitised and printed as a single line of JSON.
5. `diagops run` reads that line from the pod's log, saves it, and renders the Markdown.

The Job has `backoffLimit: 0`, because repeating a failed check would hide a fault that comes and goes. It is stopped after 120 seconds and deleted an hour after it finishes.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | No check failed. Warnings are allowed |
| 1 | At least one check failed |
| 2 | The check list is missing or malformed |

Kubernetes marks a Job as failed for both 1 and 2. `diagops` reads the exit code from the container status to tell them apart.

## Certificates

The first connection verifies the certificate properly, against `ca_file` or the system's CA list. The expiry date is then compared with `warn_days` and `fail_days`. Both limits are exclusive: with `fail_days` 7, seven days left is a warning and six is a failure.

If verification fails, the check fails. Python's `ssl` module won't decode an untrusted certificate, so the tool connects a second time without verification and reads the expiry date straight from the certificate's bytes, in `not_after()`. That connection sends no data and can't turn a failure into a pass.

The shipped list checks the API server's certificate. The CA comes from `kube-root-ca.crt`, a ConfigMap that Kubernetes puts in every namespace, so the pod needs no service account token.

## Sanitising

This happens in the pod, so the pod log is clean as well.

| Found | Replaced with |
| --- | --- |
| IPv4 or IPv6 address | `<ip-1>`, `<ip-2>` and so on |
| Host name outside the cluster | `<host-1>` and so on |
| Email address | `<email>` |
| Home folder path | `<home>` |

A value keeps the same placeholder throughout one report, so you can still see that two checks reached the same address. Left alone are loopback addresses, the ranges reserved for documentation, names ending in `.svc` or `.svc.cluster.local`, names without a dot, and reserved example domains.

A file name such as `ca.crt` looks like a host name and gets hidden too.

## Network policy

Everything in the namespace is denied by default. The diagnostics pods may reach cluster DNS, `diag-target` on 8080, and any address on 443 and 6443. The last rule is wide because the API server isn't a pod, so no selector matches it.

This affects your own checks: a target on another port is blocked until you add an egress rule.
