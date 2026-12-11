# K9s: Kubernetes Operations from the Terminal

K9s (pronounced “canines”) is an open-source, interactive terminal UI for
working with Kubernetes. It presents cluster resources as searchable,
keyboard-driven views, so operators can move between workloads, events,
configuration, and logs without repeatedly typing long `kubectl` commands.
This guide uses the local `training` namespace and `orders-api` workload from
this repository.

> **Scope and safety:** Use a disposable local cluster such as kind, minikube,
> or Docker Desktop Kubernetes. K9s uses the Kubernetes context and identity
> in your kubeconfig; it does not bypass Kubernetes RBAC. Start in read-only
> mode, verify the context and namespace, and do not use K9s against a shared
> or production cluster for this exercise.

## What K9s is used for

K9s is useful during development and incident triage to:

- Quickly scan Pods, Deployments, Services, namespaces, and recent Events.
- Filter resource lists by name or label.
- Open a resource's details and inspect container logs.
- Move between resource types and namespaces while keeping a terminal view.
- Observe status changes as Kubernetes updates resources.

K9s is a client, not a Kubernetes cluster, control plane, deployment platform,
or replacement for `kubectl`. It reads kubeconfig, connects to the API server
for the selected context, and shows only the resources/actions that the
current Kubernetes identity is allowed to access. Depending on the action and
your permissions, K9s can also edit or delete resources; this guide starts it
in read-only mode to avoid accidental changes.

Typical connection path:

```text
K9s terminal app
      |
      | kubeconfig: context, API endpoint, credentials
      v
Kubernetes API server
      |
      | authentication and RBAC authorization
      v
Pods, Deployments, Services, Events, logs, and other resources
```

K9s does not store a separate cluster login. If `kubectl` cannot reach the
intended cluster, fix the cluster or kubeconfig first. Do not copy tokens or
certificates into K9s configuration.

## Learning goals

- Install K9s and connect it to the same local cluster used by `kubectl`.
- Navigate Pods, Deployments, Services, ConfigMaps, and Events.
- Inspect Pod details and logs using the K9s views.
- Observe a readiness failure and recovery using a safe local lab change.
- Explain the difference between read-only observation and resource mutation.

## 1. Install K9s

Install K9s using the official instructions for your operating system:

- [Official installation guide](https://k9scli.io/topics/install/)
- [Official command and key reference](https://k9scli.io/topics/commands/)

For macOS with Homebrew:

```bash
brew install derailed/k9s/k9s
k9s version
```

For Windows, the official guide documents Scoop or Chocolatey:

```powershell
scoop install k9s
# Or, if you use Chocolatey:
choco install k9s
k9s version
```

For Linux, use the official installation instructions for your distribution,
or download a release binary from the
[K9s releases page](https://github.com/derailed/k9s/releases). The official
guide lists LinuxBrew and Pacman options, among others.

Check the installation and available CLI options:

```bash
k9s version
k9s help
```

The official [install guide](https://k9scli.io/topics/install/) and
[command reference](https://k9scli.io/topics/commands/) are the source of truth
for current packages and key bindings.

## 2. Prepare the local orders API

From the repository root, confirm the active context and that its nodes are
ready:

```bash
cd /path/to/Training
kubectl config current-context
kubectl get nodes
```

If you have more than one context, identify the exact local context name and
use it explicitly below. Never assume the current context is safe based only
on its name.

If the `training` namespace and app have not been deployed, build the image:

```bash
docker build -t shop-orders-api:training .
```

Load the image using the command for your local cluster. Run only one:

```bash
kind load docker-image shop-orders-api:training
```

For minikube instead:

```bash
minikube image load shop-orders-api:training
```

Then apply the training manifests and wait for rollout:

```bash
kubectl apply -f k8s/base/namespace.yaml
kubectl apply -f k8s/base/rbac.yaml -f k8s/base/app.yaml
kubectl -n training rollout status deployment/orders-api
kubectl get pods,deployments,services -n training
```

Applying manifests changes the selected cluster. Confirm `kubectl config
current-context` identifies your local cluster before running `kubectl apply`.
If Docker Desktop Kubernetes is used, make sure Kubernetes is enabled and
healthy in Docker Desktop.

## 3. Start K9s in read-only mode

K9s automatically uses the kubeconfig that `kubectl` uses (normally
`~/.kube/config`, unless `KUBECONFIG` points elsewhere). First, verify that
the local cluster works in this same terminal and OS user:

```bash
kubectl config get-contexts
kubectl config current-context
kubectl get nodes
```

`kubectl config get-contexts` lists configured contexts; the `*` marks the
current context. Confirm the selected entry is your local cluster, such as a
kind, minikube, or Docker Desktop context. `kubectl get nodes` should succeed
and show a `Ready` node. If it fails, do not launch K9s yet: start the local
cluster or repair kubeconfig first.

Capture the verified context and connect K9s explicitly to it:

```bash
KUBE_CONTEXT="$(kubectl config current-context)"
k9s --readonly --context "$KUBE_CONTEXT" -n training
```

K9s should open the resources in the `training` namespace. Confirm the context
and namespace shown in the K9s status/header before proceeding. If the
namespace has not been created, follow section 2 to deploy the local training
manifests, then reopen K9s.

Read-only mode disables K9s resource modification commands. It does not change
your Kubernetes permissions and does not make an unsafe context safe. Check
the active context every time you connect, especially when working with
multiple clusters.

To leave K9s, use `:q` or Ctrl+C. K9s does not need a separate cluster
connection: it uses the kubeconfig and credentials available to your local
Kubernetes client.

To open K9s in the Pod view immediately, use `-c pod`:

```bash
k9s --readonly --context "$KUBE_CONTEXT" -n training -c pod
```

To inspect K9s runtime paths and configuration locations, run `k9s info`.
Treat config and log files as local operational data; do not share kubeconfig
credentials or tokens.

## 4. Navigate and inspect

K9s key bindings can vary by view and version. Press `?` inside K9s to see
available actions for the current view.

| Goal | K9s action |
|---|---|
| Open Pods | Type `:pod` and press Enter |
| Open Deployments | Type `:deployment` and press Enter |
| Open Services | Type `:service` and press Enter |
| Open ConfigMaps | Type `:configmap` and press Enter |
| Open Events | Type `:events` and press Enter |
| Filter the current list | Press `/`, enter a name or filter, and press Enter |
| Describe the selected resource | Press `d` when supported by the view |
| View logs for the selected Pod/container | Press `l` when supported by the view |
| List or switch contexts | Type `:ctx`; choose only a context you recognize |
| List or switch namespaces | Type `:ns`; choose `training` for this lab |
| Show view-specific help | Press `?` |
| Exit | Type `:q` or press Ctrl+C |

Use the help overlay if a key does something different in your installed
version. Do not use delete, kill, edit, shell, or restart actions during the
read-only observation phase.

### Questions to answer in K9s

1. Is the `orders-api` Pod `Running` and ready?
2. How many Pod restarts have occurred?
3. Does the Deployment show its desired replica available?
4. Does the `orders-api` Service select the expected Pod?
5. What recent events are associated with the Pod or Deployment?
6. Do the application logs show the expected server-started message?

Compare K9s with the CLI:

```bash
kubectl get pods,deployments,services,endpointslices -n training
kubectl logs deployment/orders-api -n training --tail=30
kubectl get events -n training --sort-by=.lastTimestamp
```

K9s is a navigation and observation aid; `kubectl` remains useful for precise,
repeatable commands and automation.

## 5. Lab: observe readiness failure and recovery

This exercise changes only the disposable local `orders-api` ConfigMap. Keep
K9s open in read-only mode. Open a second terminal and verify the same local
context before applying each change:

```bash
kubectl config current-context
kubectl get namespace training
```

Set readiness to false, then restart the Deployment so the environment
variable is reloaded into its Pod:

```bash
kubectl patch configmap orders-api-config -n training \
  --type merge -p '{"data":{"APP_READY":"false"}}'
kubectl rollout restart deployment/orders-api -n training
kubectl get pods -n training -w
```

Wait until K9s (or the watch output) shows the replacement Pod as running but
not ready, then press Ctrl+C in the terminal running `kubectl get pods -w`. The
rollout will remain incomplete while readiness is false; that is expected.
In K9s:

1. Return to the Pod view with `:pod`.
2. Observe the replacement Pod and its readiness state.
3. Open its logs and confirm the process may still be running even though the
   readiness probe fails.
4. Inspect the Deployment, Service, and Events views.
5. Explain why an unready Pod should not be treated as a healthy Service
   endpoint.

The API's `/healthz` liveness probe can continue to succeed while `/readyz`
returns HTTP 503. Kubernetes readiness controls whether the Pod should receive
Service traffic; it is distinct from process liveness.

### Restore the lab

Always restore the ConfigMap value and restart the Deployment:

```bash
kubectl patch configmap orders-api-config -n training \
  --type merge -p '{"data":{"APP_READY":"true"}}'
kubectl rollout restart deployment/orders-api -n training
kubectl rollout status deployment/orders-api -n training
kubectl get pods,deployments,services,endpointslices -n training
```

Return to K9s and verify that the Pod is ready and the Deployment has an
available replica. If the Service has no ready endpoints after recovery,
inspect events, Pod status, and logs before making another change.

## 6. Troubleshooting K9s itself

### K9s shows the wrong cluster or resources

Exit K9s, then check:

```bash
kubectl config current-context
kubectl config get-contexts
kubectl get nodes
```

Reopen with an explicit context:

```bash
k9s --readonly --context "<LOCAL_CONTEXT>" -n training
```

Substitute the exact local context name shown by `kubectl config get-contexts`.
Do not paste kubeconfig credentials or tokens into chat or tickets.

### K9s cannot connect

Check that the local cluster is running, the kubeconfig context exists, and
`kubectl get nodes` succeeds under the same OS user and shell. Fix the
underlying kubeconfig or local cluster issue before trying K9s again.

### Access is denied

K9s uses the same Kubernetes identity and RBAC permissions as kubectl. Check
the current identity and ask an administrator to verify the minimum required
RBAC permissions. Do not use an administrator kubeconfig as a workaround.

## Completion checklist

- [ ] Confirm the local context before opening K9s.
- [ ] Start K9s with `--readonly` and the `training` namespace.
- [ ] Inspect Pods, Deployment, Service, ConfigMap, Events, and logs.
- [ ] Observe a readiness failure and explain why it differs from liveness.
- [ ] Restore `APP_READY=true` and confirm the Pod and Service recover.
- [ ] Identify which operations should remain read-only in a production
  incident.

Continue with the [Kubernetes debugging guide](kubernetes-debugging-guide.md)
for deeper investigation of crashes, image pulls, probes, DNS, and recovery.
