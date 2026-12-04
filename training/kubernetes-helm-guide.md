# Kubernetes and Helm Training Guide

This guide explains the Kubernetes and Helm files in this project and shows how their resources work together.

## Kubernetes folder

The files in [`../k8s/base/`](../k8s/base/) are standard Kubernetes manifests applied directly with `kubectl`.

```text
k8s/base/
├── namespace.yaml
├── rbac.yaml
└── app.yaml
```

### `namespace.yaml`

[`namespace.yaml`](../k8s/base/namespace.yaml) creates the `training` namespace.

```yaml
apiVersion: v1
kind: Namespace
metadata:
  name: training
  labels:
    app.kubernetes.io/part-of: shop-platform-lab
```

| Property | Purpose |
|---|---|
| `apiVersion: v1` | Uses the core Kubernetes API for Namespace resources. |
| `kind: Namespace` | Creates an isolated Kubernetes resource scope. |
| `metadata.name` | Names the namespace `training`. |
| `metadata.labels` | Adds organizational labels used for searching and identification. |

Useful commands:

```bash
kubectl get namespaces
kubectl get pods -n training
kubectl describe namespace training
```

A Namespace organizes resources and resource names. It does not isolate nodes or automatically provide network isolation.

### `app.yaml`

[`app.yaml`](../k8s/base/app.yaml) contains three resources separated by `---`:

- A ConfigMap
- A Deployment
- A Service

#### ConfigMap

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: orders-api-config
  namespace: training
data:
  PORT: "8080"
  APP_READY: "true"
```

| Property | Purpose |
|---|---|
| `kind: ConfigMap` | Stores non-sensitive application configuration. |
| `metadata.name` | Names the ConfigMap `orders-api-config`. |
| `metadata.namespace` | Places it in the `training` namespace. |
| `data.PORT` | Sets the application listening port to `8080`. |
| `data.APP_READY` | Controls the `/readyz` response. |

The Deployment loads every key into environment variables:

```yaml
envFrom:
  - configMapRef:
      name: orders-api-config
```

ConfigMap values are not secret values. Passwords and API keys should use Kubernetes Secrets or an external secret system.

Changing a ConfigMap does not automatically recreate an existing Pod. Restart the Deployment after changing environment variables:

```bash
kubectl patch configmap orders-api-config -n training \
  --type merge -p '{"data":{"APP_READY":"false"}}'
kubectl rollout restart deployment/orders-api -n training
```

#### Deployment metadata

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: orders-api
  namespace: training
  labels:
    app: orders-api
```

| Property | Purpose |
|---|---|
| `apiVersion: apps/v1` | Uses the Kubernetes API for workload resources. |
| `kind: Deployment` | Declares a managed application workload. |
| `metadata.name` | Names the Deployment `orders-api`. |
| `metadata.namespace` | Places it in `training`. |
| `metadata.labels` | Adds identifying labels. |

The Deployment creates a ReplicaSet. The ReplicaSet creates and replaces Pods to match the desired replica count.

#### Replica count and selector

```yaml
spec:
  replicas: 1
  selector:
    matchLabels:
      app: orders-api
```

| Property | Purpose |
|---|---|
| `replicas` | The desired number of Pods. |
| `selector.matchLabels` | Identifies Pods managed by this Deployment. |
| `app: orders-api` | The label used as the match criterion. |

The selector must match `spec.template.metadata.labels`.

```bash
kubectl get deployment,replicaset,pod -n training
kubectl describe deployment orders-api -n training
```

#### Pod template

```yaml
template:
  metadata:
    labels:
      app: orders-api
  spec:
```

The Pod template defines the Pods created by the Deployment.

| Property | Purpose |
|---|---|
| `template.metadata.labels` | Labels every Pod in the Deployment. |
| `template.spec` | Defines the Pod containers and runtime settings. |

The same `app: orders-api` label is used by the Service to discover the Pods.

#### ServiceAccount

```yaml
serviceAccountName: orders-api
```

This makes the Pod run with the `orders-api` ServiceAccount from `rbac.yaml`.

```bash
kubectl get serviceaccounts -n training
kubectl describe pod -n training -l app=orders-api
```

#### Container image

```yaml
containers:
  - name: orders-api
    image: shop-orders-api:training
    imagePullPolicy: IfNotPresent
```

| Property | Purpose |
|---|---|
| `name` | The container name inside the Pod. |
| `image` | The image to run. |
| `imagePullPolicy: IfNotPresent` | Pull the image only if it is not already present. |

For Docker Desktop, a locally built image named `shop-orders-api:training` can be used directly.

Confirm the running image:

```bash
kubectl get pod -n training -o jsonpath='{range .items[*]}{.spec.containers[*].image}{"\n"}{end}'
```

#### Container port

```yaml
ports:
  - name: http
    containerPort: 8080
```

| Property | Purpose |
|---|---|
| `name: http` | Gives the port a name that other resources can reference. |
| `containerPort: 8080` | Declares that the application listens on port 8080. |

This declaration does not itself open a firewall port. It documents and names the container port.

#### Resource requests and limits

```yaml
resources:
  requests:
    cpu: 50m
    memory: 64Mi
  limits:
    cpu: 250m
    memory: 128Mi
```

| Property | Meaning |
|---|---|
| `requests.cpu: 50m` | Requests 50 millicores during scheduling. |
| `requests.memory: 64Mi` | Requests 64 MiB of memory. |
| `limits.cpu: 250m` | Allows up to 250 millicores. |
| `limits.memory: 128Mi` | Allows up to 128 MiB. |

CPU is throttled or limited at its CPU ceiling. Exceeding the memory limit can cause `OOMKilled`.

```bash
kubectl top pod -n training
```

`kubectl top` requires Kubernetes metrics support, such as Metrics Server.

#### Liveness probe

```yaml
livenessProbe:
  httpGet:
    path: /healthz
    port: http
  initialDelaySeconds: 2
  periodSeconds: 10
```

| Property | Purpose |
|---|---|
| `path: /healthz` | The process-health endpoint. |
| `port: http` | Uses the named container port. |
| `initialDelaySeconds: 2` | Waits two seconds before the first check. |
| `periodSeconds: 10` | Checks every ten seconds. |

A failed liveness probe tells Kubernetes to restart the container.

#### Readiness probe

```yaml
readinessProbe:
  httpGet:
    path: /readyz
    port: http
  periodSeconds: 5
```

Readiness controls whether Kubernetes includes the Pod in Service endpoints.

A readiness failure does not necessarily restart the container.

```bash
kubectl patch configmap orders-api-config -n training \
  --type merge -p '{"data":{"APP_READY":"false"}}'
kubectl rollout restart deployment/orders-api -n training
kubectl get pod -n training
kubectl get endpointslice -n training
```

Restore it with:

```bash
kubectl patch configmap orders-api-config -n training \
  --type merge -p '{"data":{"APP_READY":"true"}}'
kubectl rollout restart deployment/orders-api -n training
```

#### Container security context

```yaml
securityContext:
  allowPrivilegeEscalation: false
  readOnlyRootFilesystem: true
  runAsNonRoot: true
  runAsUser: 10001
  capabilities:
    drop: ["ALL"]
```

| Property | Purpose |
|---|---|
| `allowPrivilegeEscalation: false` | Prevents gaining additional Linux privileges. |
| `readOnlyRootFilesystem: true` | Prevents writes to the container root filesystem. |
| `runAsNonRoot: true` | Requires a non-root container user. |
| `runAsUser: 10001` | Runs using numeric UID `10001`. |
| `capabilities.drop: ["ALL"]` | Removes Linux capabilities. |

The Dockerfile uses the matching UID `10001`.

#### Pod security context

```yaml
securityContext:
  seccompProfile:
    type: RuntimeDefault
```

This applies the runtime’s default system-call filtering policy.

#### Service

```yaml
apiVersion: v1
kind: Service
metadata:
  name: orders-api
  namespace: training
  labels:
    app: orders-api
spec:
  type: ClusterIP
  selector:
    app: orders-api
  ports:
    - name: http
      port: 80
      targetPort: http
```

| Property | Purpose |
|---|---|
| `type: ClusterIP` | Provides an internal cluster-only virtual IP. |
| `selector.app` | Finds Pods with label `app: orders-api`. |
| `port: 80` | Port exposed by the Service. |
| `targetPort: http` | Routes to the container port named `http`. |

Request route:

```text
In-cluster client or port-forward
        ↓
orders-api Service on port 80
        ↓
Pod container port 8080
        ↓
Python application
```

Inspect the networking objects:

```bash
kubectl describe service orders-api -n training
kubectl get endpointslice -n training
```

### `rbac.yaml`

[`rbac.yaml`](../k8s/base/rbac.yaml) creates the workload identity and namespace-local permissions.

#### ServiceAccount

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: orders-api
  namespace: training
automountServiceAccountToken: false
```

A ServiceAccount represents a workload identity.

`automountServiceAccountToken: false` prevents Kubernetes from automatically mounting a Kubernetes API token. The application does not need Kubernetes API access.

#### Role

```yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: orders-api-read-config
  namespace: training
rules:
  - apiGroups: [""]
    resources: ["configmaps"]
    resourceNames: ["orders-api-config"]
    verbs: ["get"]
```

| Property | Purpose |
|---|---|
| `apiGroups: [""]` | Uses the core Kubernetes API group. |
| `resources: ["configmaps"]` | Applies to ConfigMap resources. |
| `resourceNames` | Restricts access to one named ConfigMap. |
| `verbs: ["get"]` | Allows reading a specific object. |

This Role does not allow listing, updating, or deleting ConfigMaps.

#### RoleBinding

```yaml
subjects:
  - kind: ServiceAccount
    name: orders-api
    namespace: training
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: Role
  name: orders-api-read-config
```

A RoleBinding connects:

```text
ServiceAccount → RoleBinding → Role → resource and verb
```

Test access:

```bash
kubectl auth can-i get configmaps \
  --resource-name=orders-api-config \
  --as=system:serviceaccount:training:orders-api \
  -n training

kubectl auth can-i get configmaps \
  --resource-name=another-config \
  --as=system:serviceaccount:training:orders-api \
  -n training
```

The first command should be allowed; the second should be denied.

## Helm folder

The chart is in [`../helm/orders/`](../helm/orders/).

```text
helm/orders/
├── Chart.yaml
├── values.yaml
└── templates/
    ├── deployment.yaml
    └── service.yaml
```

Helm combines chart metadata, default values, templates, and release values to render Kubernetes manifests.

```bash
helm template training helm/orders
helm template training helm/orders --set replicaCount=3
```

### `Chart.yaml`

[`Chart.yaml`](../helm/orders/Chart.yaml) describes the chart package.

```yaml
apiVersion: v2
name: orders-api
description: Shop Platform operations training API
type: application
version: 0.1.0
appVersion: "1.0.0"
```

| Property | Purpose |
|---|---|
| `apiVersion: v2` | Helm 3 chart format. |
| `name` | Chart package name. |
| `description` | Human-readable chart purpose. |
| `type: application` | Deployable application chart. |
| `version` | Chart version; increase it when the chart changes. |
| `appVersion` | Version of the application packaged by the chart. |

### `values.yaml`

[`values.yaml`](../helm/orders/values.yaml) provides default template values.

#### Replicas

```yaml
replicaCount: 1
```

Controls the Deployment replica count.

#### Image

```yaml
image:
  repository: shop-orders-api
  tag: training
  pullPolicy: IfNotPresent
```

Controls the image repository, tag, and pull policy.

#### Service

```yaml
service:
  type: ClusterIP
  port: 80
  targetPort: 8080
```

Controls the Service type, Service port, and container target port.

#### Readiness

```yaml
app:
  ready: "true"
```

Controls the application’s `APP_READY` environment variable.

#### Resources

```yaml
resources:
  requests:
    cpu: 50m
    memory: 64Mi
  limits:
    cpu: 250m
    memory: 128Mi
```

Controls resource requests and limits for the container.

Override values without editing the file:

```bash
helm upgrade training helm/orders \
  --set replicaCount=2 \
  --set app.ready=false \
  -n training
```

Render them into YAML:

```bash
helm template training helm/orders --set replicaCount=3
```

### `templates/deployment.yaml`

[`deployment.yaml`](../helm/orders/templates/deployment.yaml) is the templated Kubernetes Deployment.

#### Release name

```yaml
metadata:
  name: {{ .Release.Name }}
```

`.Release.Name` comes from the Helm installation command.

For:

```bash
helm install training helm/orders
```

the object name becomes `training`.

#### Release labels

```yaml
labels:
  app.kubernetes.io/name: orders-api
  app.kubernetes.io/instance: {{ .Release.Name }}
```

The `instance` label identifies resources belonging to a Helm release.

#### Replica count

```yaml
spec:
  replicas: {{ .Values.replicaCount }}
```

This reads `replicaCount` from `values.yaml`.

#### Image

```yaml
image: "{{ .Values.image.repository }}:{{ .Values.image.tag }}"
imagePullPolicy: {{ .Values.image.pullPolicy }}
```

The default values render as:

```yaml
image: "shop-orders-api:training"
```

#### Container port

```yaml
ports:
  - name: http
    containerPort: {{ .Values.service.targetPort }}
```

The default target port renders as `8080`.

#### Environment variables

```yaml
env:
  - name: PORT
    value: {{ .Values.service.targetPort | quote }}
  - name: APP_READY
    value: {{ .Values.app.ready | quote }}
```

The `quote` function ensures values render as YAML strings.

#### Resource rendering

```yaml
resources:
  {{- toYaml .Values.resources | nindent 12 }}
```

| Expression | Purpose |
|---|---|
| `.Values.resources` | Reads the `resources` value. |
| `toYaml` | Converts the value into YAML text. |
| `nindent 12` | Indents the generated YAML by twelve spaces. |

#### Security and probes

The Helm Deployment template contains:

- `/healthz` liveness probe
- `/readyz` readiness probe
- read-only root filesystem
- non-root execution
- removed Linux capabilities
- default seccomp profile

These enforce the same security and health behavior as the direct Kubernetes manifest.

### `templates/service.yaml`

[`service.yaml`](../helm/orders/templates/service.yaml) is the templated Kubernetes Service.

```yaml
metadata:
  name: {{ .Release.Name }}

spec:
  type: {{ .Values.service.type }}
  selector:
    app.kubernetes.io/instance: {{ .Release.Name }}
  ports:
    - name: http
      port: {{ .Values.service.port }}
      targetPort: http
```

| Property | Purpose |
|---|---|
| `metadata.name` | Uses the Helm release name. |
| `type` | Reads the Service type from values. |
| `selector` | Matches the Helm release label on Pods. |
| `port` | Reads the Service port from values. |
| `targetPort: http` | Uses the named container port. |

For a release named `training`, this template creates a Service named `training`, with a default listener port of `80`.

## Direct Kubernetes versus Helm

| Area | Direct manifest | Helm chart |
|---|---|---|
| Application name | Fixed `orders-api` | Uses the Helm release name. |
| Replica count | Fixed in YAML | Reads `replicaCount` from values. |
| Image | Fixed image text | Reads repository and tag values. |
| Readiness | Stored in a ConfigMap | Stored in environment values. |
| Customization | Edit YAML | Override values with `--set` or a values file. |
| Release management | Apply and delete resources | Upgrade, rollback, and track release history. |

## Basic Helm lifecycle

Install:

```bash
helm install training helm/orders -n training --create-namespace
```

Check:

```bash
helm list -n training
helm get manifest training -n training
helm get values training -n training
helm history training -n training
```

Upgrade:

```bash
helm upgrade training helm/orders -n training --set replicaCount=2
```

Rollback:

```bash
helm rollback training 1 -n training
```

Uninstall:

```bash
helm uninstall training -n training
```

## Dockerfile relationship

The [Dockerfile](../../Dockerfile) builds the application image. It copies the Python application and runs it as UID `10001`:

```dockerfile
WORKDIR /app
COPY app/ ./app/
USER 10001:10001
EXPOSE 8080
CMD ["python", "app/main.py"]
```

The Kubernetes container security context uses the same UID:

```yaml
runAsUser: 10001
```

This avoids running the application as root.

## One-concept-at-a-time commands

```bash
# Workloads
kubectl get deployment,replicaset,pod -n training

# Pod details and container status
kubectl describe pod -n training

# Networking
kubectl get service,endpointslice -n training
kubectl describe service orders-api -n training

# Configuration
kubectl get configmap orders-api-config -n training -o yaml

# Authorization
kubectl get serviceaccount,role,rolebinding -n training

# Logs and events
kubectl logs deployment/orders-api -n training --tail=50
kubectl get events -n training --sort-by=.lastTimestamp

# Render Helm manifests
helm template training helm/orders
```
