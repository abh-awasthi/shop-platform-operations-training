# Kubernetes Debugging: Hands-on Guide

This is the next lab after [Kubernetes and Helm](kubernetes-helm-guide.md).
It uses the `orders-api` app in the `training` namespace and a local Kubernetes
cluster such as Docker Desktop Kubernetes.

The goal is to troubleshoot from evidence, not guess:

1. Establish what is broken and its impact.
2. Inspect status, events, logs, probes, and network endpoints.
3. Form one hypothesis and test it.
4. Make the smallest safe change.
5. Verify recovery and record what you learned.

## Before starting

Run these commands from a terminal. Keep any existing port-forward terminal
open; use another terminal for the commands in this guide.

```bash
kubectl config current-context
kubectl get nodes
kubectl get pods,deployments,services -n training
kubectl -n training rollout status deployment/orders-api
```

The cluster should have a `Ready` node and the app should have one ready Pod.
If the namespace or app does not exist, deploy the project manifests:

```bash
cd /path/to/Training
kubectl apply -f k8s/base/namespace.yaml
kubectl apply -f k8s/base/rbac.yaml -f k8s/base/app.yaml
kubectl -n training rollout status deployment/orders-api
```

The commands that intentionally introduce a fault below only change a disposable
lab resource. Follow each recovery section before moving on.

## 1. Use a standard first-response checklist

Start broad, then narrow:

```bash
kubectl get pods -n training -o wide
kubectl get deployments,replicasets,services,endpointslices -n training
kubectl get events -n training --sort-by=.lastTimestamp
kubectl describe deployment orders-api -n training
kubectl describe pods -n training -l app=orders-api
kubectl logs deployment/orders-api -n training --all-containers=true --tail=100
```

Questions to answer:

- Is the Pod created, scheduled, running, and ready?
- Did it restart? What is the last termination reason?
- Does the Service have endpoints?
- Are recent events reporting scheduling, image, mount, probe, or resource errors?
- Do application logs show the request or error you expect?

`kubectl get` gives a quick state summary; `describe` includes conditions, recent
events, probes, and container state. Events expire, so collect them while the
problem is happening.

## 2. Diagnose Pod states

Use the Pod status as a clue, then inspect details:

```bash
kubectl get pods -n training -o wide
kubectl describe pod -n training -l app=orders-api
kubectl get events -n training --sort-by=.lastTimestamp
```

Common states and where to look:

| State or symptom | First evidence to inspect |
|---|---|
| `Pending` | `describe pod`; scheduling events, node capacity, requests, PVCs, taints |
| `ImagePullBackOff` / `ErrImagePull` | `describe pod`; image name/tag, registry access, pull secret |
| `CrashLoopBackOff` | current and previous logs, exit code, command, config, probe events |
| `Running` but `0/1` ready | readiness probe, Pod conditions, Service endpoints |
| `OOMKilled` | last container state, memory limit/usage, events, previous logs |
| `CreateContainerConfigError` | referenced ConfigMap/Secret and container configuration |

These are symptoms, not root causes. For example, `CrashLoopBackOff` is a retry
delay after repeated container exits; it does not explain why the process exits.

### Safe CrashLoopBackOff exercise

Create a separate Pod whose command exits immediately. This does not change the
orders Deployment:

```bash
kubectl run crash-demo -n training \
  --image=busybox:1.36 \
  --command -- /bin/sh -c 'echo "intentional lab exit"; exit 1'
```

Watch the Pod and inspect its state:

```bash
kubectl get pod crash-demo -n training -w
```

Press Ctrl+C after you see repeated restarts or `CrashLoopBackOff`, then inspect:

```bash
kubectl describe pod crash-demo -n training
kubectl logs crash-demo -n training
kubectl logs crash-demo -n training --previous
kubectl get events -n training --sort-by=.lastTimestamp
```

`--previous` asks for logs from the previous container instance. If the image
cannot be pulled, diagnose the image pull first instead of treating it as a
crash loop. The first pull may take a little time.

Clean up the exercise:

```bash
kubectl delete pod crash-demo -n training
```

## 3. Diagnose and recover an image-pull failure

Create an isolated Deployment with a tag that does not exist:

```bash
kubectl create deployment image-pull-demo -n training \
  --image=shop-orders-api:does-not-exist
kubectl get pods -n training -w
```

Press Ctrl+C after it reports an image-pull error. Inspect:

```bash
kubectl describe deployment image-pull-demo -n training
kubectl describe pod -n training -l app=image-pull-demo
kubectl get events -n training --sort-by=.lastTimestamp
```

Look for the exact image reference and messages such as `manifest unknown`,
`not found`, or an authorization/network error. Recover by removing the
disposable Deployment:

```bash
kubectl delete deployment image-pull-demo -n training
```

For the real orders app, check that the image exists in the cluster or registry
before changing it:

```bash
kubectl get deployment orders-api -n training \
  -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'
docker image inspect shop-orders-api:training
```

## 4. Separate readiness from liveness

This application has distinct endpoints:

- `/healthz`: process liveness; returns healthy even when the app is not ready.
- `/readyz`: traffic readiness; returns HTTP 503 when `APP_READY=false`.

Save the current setting and check the starting state:

```bash
kubectl get configmap orders-api-config -n training \
  -o jsonpath='{.data.APP_READY}{"\n"}'
kubectl get pods,endpointslices -n training
```

Set readiness to false. Environment variables are read at container startup, so
restart the Deployment to apply this ConfigMap change:

```bash
kubectl patch configmap orders-api-config -n training \
  --type merge -p '{"data":{"APP_READY":"false"}}'
kubectl rollout restart deployment/orders-api -n training
kubectl -n training rollout status deployment/orders-api
```

Observe the Pod and Service:

```bash
kubectl get pods -n training
kubectl describe pod -n training -l app=orders-api
kubectl get endpointslices -n training
kubectl get events -n training --sort-by=.lastTimestamp
```

Expected: the Pod process stays `Running`, but the Pod is not `Ready`; the
readiness probe reports HTTP 503, and the Service should not send traffic to the
unready Pod. A readiness failure alone should not restart the container.

Restore readiness immediately:

```bash
kubectl patch configmap orders-api-config -n training \
  --type merge -p '{"data":{"APP_READY":"true"}}'
kubectl rollout restart deployment/orders-api -n training
kubectl -n training rollout status deployment/orders-api
kubectl get pods,endpointslices -n training
```

Expected: Pod readiness returns and the Service has a ready endpoint.

## 5. Diagnose missing Service endpoints

A Service selects Pods by label. The app Service expects `app: orders-api`.
Inspect the selectors and the actual Pod labels:

```bash
kubectl get service orders-api -n training -o yaml
kubectl get pods -n training --show-labels
kubectl get endpointslices -n training
```

For a safe selector-mismatch demo, change the Service selector temporarily:

```bash
kubectl patch service orders-api -n training \
  --type merge -p '{"spec":{"selector":{"app":"does-not-match"}}}'
kubectl get endpointslices -n training
```

Expected: the Service no longer has a ready backend endpoint. Restore the
selector:

```bash
kubectl patch service orders-api -n training \
  --type merge -p '{"spec":{"selector":{"app":"orders-api"}}}'
kubectl get endpointslices -n training
```

This lab changes only the Service selector and restores it explicitly. In a real
incident, do not edit selectors until you confirm the Service and Pod labels.

## 6. Read application and previous-container logs

Current logs:

```bash
kubectl logs deployment/orders-api -n training --tail=100
```

If a container has restarted, inspect its previous instance:

```bash
kubectl logs deployment/orders-api -n training --previous
```

`--previous` is useful only when Kubernetes still has a previous container
instance for that Pod. The API writes JSON request logs to stdout, which
Kubernetes captures.

To follow logs during a request:

```bash
kubectl logs -f deployment/orders-api -n training
```

In another terminal, with the port-forward still running:

```bash
curl -sS http://localhost:8080/healthz
curl -sS -X POST http://localhost:8080/orders \
  -H 'Content-Type: application/json' \
  -d '{"customer":"Ada","item":"book","quantity":2}'
```

Stop following logs with Ctrl+C. This only stops the log command; it does not
stop the application.

## 7. Investigate OOMKilled without exhausting memory

Do not deliberately exhaust memory on your laptop. Practice reading the
diagnostic evidence instead:

```bash
kubectl get pods -n training
kubectl describe pod -n training -l app=orders-api
kubectl get pod -n training -l app=orders-api \
  -o jsonpath='{range .items[*].status.containerStatuses[*]}current={.state.terminated.reason} last={.lastState.terminated.reason} exit={.lastState.terminated.exitCode}{"\n"}{end}'
kubectl logs deployment/orders-api -n training --previous
kubectl get events -n training --sort-by=.lastTimestamp
kubectl top pod -n training
```

The sample container has a memory limit of `128Mi` in
[`../k8s/base/app.yaml`](../k8s/base/app.yaml). Check the observed usage and
container termination reason against that limit.

Interpret carefully:

- `OOMKilled` is direct evidence Kubernetes reports that the container was
  killed for exceeding memory.
- Exit code `137` often means SIGKILL, but by itself does not prove an OOM.
- `kubectl top` is a point-in-time measurement and may miss a short spike.
- Previous logs may stop abruptly because the process was killed.

Before adjusting limits, identify whether memory grew steadily, spiked, or was
caused by expected workload. Compare requests/limits, application behavior,
container metrics, and node pressure.

## 8. Check Service DNS

Inside a cluster, a Service can be addressed by its short name from the same
namespace (`orders-api`) or by its fully qualified name:

```text
orders-api.training.svc.cluster.local
```

Start a temporary DNS-check Pod. This pulls a small BusyBox image if it is not
already available:

```bash
kubectl run dns-check -n training \
  --image=busybox:1.36 \
  --restart=Never \
  --command -- sleep 300
kubectl wait -n training --for=condition=Ready pod/dns-check --timeout=90s
```

Query the Service name:

```bash
kubectl exec dns-check -n training -- nslookup orders-api
kubectl exec dns-check -n training -- \
  nslookup orders-api.training.svc.cluster.local
```

Then test HTTP from inside the cluster:

```bash
kubectl exec dns-check -n training -- \
  wget -qO- http://orders-api/healthz
```

Expected: DNS returns the Service ClusterIP, and HTTP returns the health JSON.
If this fails, inspect in order:

```bash
kubectl get service orders-api -n training
kubectl get endpointslices -n training
kubectl get pods -n training -o wide
kubectl get pods -n kube-system
kubectl logs -n kube-system -l k8s-app=kube-dns --tail=100
```

Check the namespace, spelling, Service existence, ready endpoints, and CoreDNS
before changing DNS settings. CoreDNS labels/log access can differ by cluster;
if the selector returns no Pods, inspect `kubectl get pods -n kube-system
--show-labels` to identify the DNS Pods.

Remove the temporary Pod:

```bash
kubectl delete pod dns-check -n training
```

If the BusyBox image cannot be pulled, use the Pod's events to diagnose that
first; it is separate from DNS.

## 9. Recovery checklist

Before ending the lab, verify:

```bash
kubectl -n training rollout status deployment/orders-api
kubectl get pods,deployments,services,endpointslices -n training
kubectl get configmap orders-api-config -n training \
  -o jsonpath='{.data.APP_READY}{"\n"}'
kubectl get deployments -n training
```

Expected:

- `APP_READY` is `true`.
- `orders-api` has an available replica and a ready Pod.
- Its Service has a ready endpoint.
- `image-pull-demo`, `crash-demo`, and `dns-check` no longer exist.

If the API's port-forward is active, verify it:

```bash
curl -i http://localhost:8080/healthz
curl -i http://localhost:8080/readyz
```

Both should return HTTP 200. Stop port-forward with Ctrl+C when finished.

## Incident note template

After each exercise, record:

```text
Symptom:
Impact:
Evidence (commands/output):
Hypothesis:
Test:
Root cause:
Mitigation/recovery:
Verification:
Follow-up:
```

Keep observations separate from assumptions. For example, “readiness probe
returned HTTP 503” is evidence; “the whole cluster DNS is broken” is a
hypothesis that requires testing.
