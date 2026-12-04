# Production Debugging and Incident Management

This guide follows the Kubernetes, Splunk, and monitoring labs. It applies a
repeatable incident process to the sample `orders-api` in the `training`
namespace. The same habits apply to services running on other platforms.

The goal is to restore service safely while preserving enough evidence to
understand what happened:

1. Assess customer impact and establish incident ownership.
2. Gather time-bounded evidence from the application, Kubernetes, and
   monitoring tools.
3. Form a testable hypothesis and choose the least risky mitigation.
4. Verify recovery from the user's point of view.
5. Record the timeline, cause, and follow-up work.

> **Use only a disposable training environment for fault injection.** Never
> change a production ConfigMap, Deployment, Service, or alert as part of this
> exercise. Do not copy customer data, credentials, or unapproved production
> logs into the lab.

## 1. Prepare the lab

From the project directory, confirm the cluster and application are available:

```bash
kubectl config current-context
kubectl get nodes
kubectl get pods,deployments,services -n training
kubectl -n training rollout status deployment/orders-api
```

The context should be the intended local cluster, such as `docker-desktop`.
If Kubernetes is unavailable, start Docker Desktop and wait for Kubernetes to
be ready before continuing. If the application has not been deployed:

```bash
kubectl apply -f k8s/base/namespace.yaml
kubectl apply -f k8s/base/rbac.yaml -f k8s/base/app.yaml
kubectl -n training rollout status deployment/orders-api
```

Start a port-forward in a dedicated terminal and leave it running:

```bash
kubectl port-forward -n training service/orders-api 8080:80
```

In another terminal, confirm the baseline:

```bash
curl -i http://localhost:8080/healthz
curl -i http://localhost:8080/readyz
```

Both should return HTTP 200. If another local process uses port 8080, select
another local port, for example `18080:80`, and use that port in subsequent
`curl` commands.

## 2. Incident response principles

### Stabilize before diagnosing deeply

- Start with impact: which users or operations are affected, and since when?
- Assign one incident lead to coordinate decisions and updates. Other people
  can investigate separate hypotheses.
- Prefer a reversible mitigation that reduces impact. Avoid making several
  changes at once.
- Keep a timestamped record of commands, observations, and changes.
- Preserve useful evidence before restarting or replacing a failing process.
- Verify recovery through the same user-visible path that showed the failure.

### Severity is about impact

Use your organization's severity policy when one exists. For a training
exercise, describe severity using observable impact rather than guessing at a
label:

| Impact | Example |
|---|---|
| Broad outage | Most or all users cannot create or retrieve orders. |
| Partial degradation | A subset of requests fail, or latency/errors are elevated. |
| Limited issue | A non-critical feature or one test environment is affected. |

Record scope and confidence. “One request returned 503” is evidence; “all
customers are affected” requires broader evidence.

### Keep communications useful

An incident update should state:

- **Impact:** what users cannot do, and how broadly.
- **Start/detection time:** include the time zone.
- **Current action:** what is being investigated or mitigated.
- **Next update:** when people should expect another update.

Avoid unsupported root-cause claims while investigating. Separate facts from
hypotheses.

## 3. First-response checklist

Capture a short baseline before changing anything:

```bash
date -u
kubectl get pods -n training -o wide
kubectl get deployments,replicasets,services,endpointslices -n training
kubectl get events -n training --sort-by=.lastTimestamp
kubectl describe deployment orders-api -n training
kubectl logs deployment/orders-api -n training --all-containers=true --tail=100
```

Check the customer-facing path:

```bash
curl -sS -o /dev/null -w 'healthz HTTP %{http_code} in %{time_total}s\n' \
  http://localhost:8080/healthz
curl -sS -o /dev/null -w 'readyz HTTP %{http_code} in %{time_total}s\n' \
  http://localhost:8080/readyz
```

Ask:

- What is failing: health, readiness, order creation, or only one route?
- How many replicas are ready? Is the Service routing to any endpoints?
- Did a rollout, configuration change, or dependency change happen near the
  start time?
- Are errors increasing, or was this an isolated test request?
- What evidence would disprove the current leading hypothesis?

Record output or relevant excerpts in the incident notes, but do not paste
tokens, passwords, authorization headers, or sensitive payloads into tickets
or chat.

## 4. Follow the evidence

| Signal | Useful evidence | What it helps establish |
|---|---|---|
| User-visible checks | `curl` status and response time | Whether the service works through the tested route |
| Deployment and Pod state | `kubectl get`, `describe`, rollout status | Readiness, restarts, image, probes, scheduling, and rollout state |
| Kubernetes events | Events sorted by timestamp | Recent scheduling, image, probe, and resource failures |
| Application logs | Current and previous container logs | Request failures, startup errors, and process exits |
| Metrics | Prometheus or `/metrics` | Error trend and traffic trend over time |
| Searchable logs | Splunk search over a bounded time range | Request patterns and status codes, if events were ingested |

For a restarting Pod, capture its previous logs before they are lost:

```bash
kubectl logs -n training -l app=orders-api \
  --all-containers=true --previous --tail=100
```

For the local API, Prometheus-format counters are available through the
port-forward:

```bash
curl -sS http://localhost:8080/metrics
```

The sample exposes `orders_created_total` and `http_errors_total`. These are
process-local counters and reset when the application restarts. A counter
increase is more useful than its absolute value; with Prometheus, for example:

```promql
increase(http_errors_total[5m])
increase(orders_created_total[5m])
```

In Splunk, use a bounded time range and the configured index/sourcetype. This
sample records the HTTP status inside `message`, not in a dedicated field, and
normal HTTP error responses still have `level=INFO`:

```spl
index=main sourcetype=shop:orders
| spath
| rex field=message "\" (?<status_code>[1-5][0-9][0-9]) "
| eval status_code=tonumber(status_code)
| stats count by status_code
| sort status_code
```

No search results do not prove that no requests failed: first confirm that the
logs were forwarded and indexed in the selected time range.

## 5. Hands-on incident: readiness failure

This exercise intentionally removes the only app Pod from Service traffic.
Run it only in the local disposable cluster. Keep the port-forward terminal
open; it can report a lost connection while the Pod is replaced.

### A. Establish the baseline

```bash
kubectl get pods,deployments -n training
curl -i http://localhost:8080/healthz
curl -i http://localhost:8080/readyz
```

Expected: the Pod is ready and both endpoints return HTTP 200.

### B. Inject the training fault

The Deployment reads `APP_READY` from a ConfigMap at startup. Set it to false
and restart the Deployment to apply the change:

```bash
kubectl patch configmap orders-api-config -n training \
  --type merge -p '{"data":{"APP_READY":"false"}}'
kubectl rollout restart deployment/orders-api -n training
kubectl -n training rollout status deployment/orders-api
```

### C. Triage before changing anything else

```bash
kubectl get pods,deployments -n training
kubectl describe pods -n training -l app=orders-api
kubectl get endpointslices -n training
kubectl get events -n training --sort-by=.lastTimestamp
kubectl logs deployment/orders-api -n training --tail=50
```

Test both health endpoints:

```bash
curl -i http://localhost:8080/healthz
curl -i http://localhost:8080/readyz
```

Expected evidence: the process remains live, `/healthz` returns 200, but
`/readyz` returns 503 and the Pod is not ready. With one replica, the Service
has no ready backend, so requests through its port-forward may fail. This
distinguishes a readiness issue from a crashed process.

Write a short hypothesis before recovery, for example: “The Pod is running,
but readiness is failing because the startup configuration set `APP_READY` to
false.”

### D. Mitigate and verify recovery

Restore the setting and restart the Deployment:

```bash
kubectl patch configmap orders-api-config -n training \
  --type merge -p '{"data":{"APP_READY":"true"}}'
kubectl rollout restart deployment/orders-api -n training
kubectl -n training rollout status deployment/orders-api
kubectl get pods,endpointslices -n training
```

Confirm that the Pod is ready, the Service has an endpoint, and the user path
works again:

```bash
curl -i http://localhost:8080/healthz
curl -i http://localhost:8080/readyz
curl -sS -o /dev/null -w 'orders HTTP %{http_code}\n' \
  http://localhost:8080/orders
```

Expected: all requests return HTTP 200. If port-forward exited during the
exercise, start it again after the rollout completes.

## 6. Recovery and change safety

Before applying a mitigation, ask:

1. Does it address the observed failure mode?
2. Is the change reversible?
3. Could it increase impact or destroy evidence?
4. How will recovery be measured?
5. Who needs to know about the action?

For a suspected bad rollout, inspect history and status before rollback:

```bash
kubectl rollout history deployment/orders-api -n training
kubectl rollout status deployment/orders-api -n training
kubectl describe deployment orders-api -n training
```

Only use `kubectl rollout undo` when you have confirmed a prior known-good
revision and are authorized to roll back. Afterward, verify the rollout, ready
endpoints, and user-facing requests. Do not assume that restarting a Pod fixes
the cause.

## 7. Close the incident and learn

An incident can be considered recovered when:

- The user-visible operation succeeds consistently.
- The expected number of Pods are ready and Service endpoints exist.
- Error and latency signals have returned to an acceptable baseline.
- The mitigation is understood, recorded, and stable for an agreed observation
  period.
- Stakeholders have received a recovery update.

Keep the review blameless and focused on system conditions and improvements.
Distinguish the trigger from contributing factors and detection gaps. Follow-up
items should have an owner and a due date.

### Incident record template

```text
Incident title:
Date/time and time zone:
Impact and affected users:
Detection source:
Start time / detection time / recovery time:
Timeline of observations and actions:
Evidence (logs, metrics, events, request checks):
Leading hypothesis and what tested it:
Mitigation and recovery verification:
Trigger:
Contributing factors:
What worked well:
What made response harder:
Follow-up actions (owner and due date):
```

## 8. Completion checklist

- I can describe impact using evidence rather than assumptions.
- I can collect timestamped Kubernetes status, events, logs, and user-facing
  checks before a recovery action.
- I can separate liveness, readiness, and application-level failures.
- I can state a hypothesis and identify a check that could disprove it.
- I can choose a reversible mitigation and verify recovery from the user path.
- I can write a blameless timeline and assign actionable follow-up work.

## Next topic

Continue with **Helm Charts** using
[the Kubernetes and Helm guide](kubernetes-helm-guide.md), or proceed to the
next project-specific topic in the training sequence.
