# Network diagnostics

Generated 2026-12-24T15:02:58Z. 7 pass, 0 warn, 0 fail.

| Status | Check | Type | Target | Detail | Time |
| --- | --- | --- | --- | --- | --- |
| pass | Cluster DNS answers | dns | kubernetes.default.svc.cluster.local | resolved to &lt;ip-1> | 101 ms |
| pass | Service name resolves | dns | diag-target.net-diag.svc.cluster.local | resolved to &lt;ip-2> | 4 ms |
| pass | Unknown name does not resolve | dns | no-such-service.net-diag.svc.cluster.local | name did not resolve (failure expected) | 4 ms |
| pass | Pod to service over TCP | tcp | diag-target:8080 | connected | 2 ms |
| pass | Pod to service over HTTP | http | diag-target:8080 | HTTP 200, expected 200 | 3 ms |
| pass | Undeclared port is closed | tcp | diag-target:9090 | timed out (failure expected) | 3004 ms |
| pass | API server certificate | tls | kubernetes.default.svc:443 | expires 2027-12-24, 364 days left | 95 ms |
