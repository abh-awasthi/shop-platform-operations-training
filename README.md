# Shop Platform Operations Training Lab

A small, local-first training project for learning how to build, deploy, monitor,
and troubleshoot a service-oriented platform. The runnable core is a dependency-
free Python order API. The Kubernetes, K9s, Helm, Jsonnet, CI, Spinnaker,
monitoring, Splunk, and Pulumi examples provide realistic practice material
around that API.

> **Training environment only.** Examples are intentionally small and are not
> production-ready. In particular, the API stores data in memory and has no
> authentication. Do not expose it to the public internet or use real customer
> data. Pulumi exercises require an explicitly configured, disposable AWS
> account; no cloud resources are created by the local setup.

## Get started

Requirements for the core lab: Python 3.10+ and `make` (or run the commands
directly). Docker is optional.

```bash
make test
make run
```

In another terminal:

```bash
curl -sS http://localhost:8080/healthz
curl -sS http://localhost:8080/readyz
curl -sS -X POST http://localhost:8080/orders \
  -H 'Content-Type: application/json' \
  -d '{"customer":"Ada","item":"book","quantity":2}'
curl -sS http://localhost:8080/orders
curl -sS http://localhost:8080/metrics
```

The API listens on `PORT` (default `8080`). Set `APP_READY=false` to make the
readiness check return HTTP 503; liveness remains healthy. Orders live only in
process memory and disappear when the service restarts.

### Run locally on Windows with Docker Desktop

This runs the app as a Docker container; you do not need to install Python or
set up Kubernetes for this first demo.

1. Install and start Docker Desktop. Wait until it reports that Docker is
   running. The app image is Linux-based, so Docker Desktop must be using Linux
   containers (the default with the WSL 2 engine).
2. Open **PowerShell** and change to the project folder. Use the actual path
   where you extracted or saved this project:

   ```powershell
   cd C:\path\to\Training
   ```

3. Check that Docker and Compose are available:

   ```powershell
   docker info
   docker compose version
   ```

4. Build the image and start the app, Prometheus, and Grafana:

   ```powershell
   docker compose up --build -d
   docker compose ps
   ```

   The first build downloads the Python base image and may take a few minutes.
   The app is on port `8080`, Prometheus on port `9090`, and Grafana on port
   `3000`. Follow the [Grafana guide](training/grafana-guide.md) for dashboard
   setup.

5. Check the app from PowerShell:

   ```powershell
   Invoke-RestMethod http://localhost:8080/healthz
   Invoke-RestMethod http://localhost:8080/readyz
   ```

   Both should return a healthy response. Create an example order:

   ```powershell
   $body = @{
     customer = "Ada"
     item = "book"
     quantity = 2
   } | ConvertTo-Json

   Invoke-RestMethod `
     -Uri http://localhost:8080/orders `
     -Method Post `
     -ContentType "application/json" `
     -Body $body

   Invoke-RestMethod http://localhost:8080/orders
   Invoke-WebRequest http://localhost:8080/metrics
   ```

6. To inspect logs or stop the containers:

   ```powershell
   docker compose logs -f orders-api
   ```

   Press **Ctrl+C** to stop following logs; containers continue running. Stop
   the    Compose services with:

   ```powershell
   docker compose down
   ```

If port `8080`, `9090`, or `3000` is already in use, stop the other service
using that port or change the corresponding host-side port mapping in
`compose.yaml`.
Orders are kept in app memory and disappear when the container restarts.

### Optional local Kubernetes cluster

Build the image and make it available to your local cluster:

```bash
docker build -t shop-orders-api:training .
# Choose the command matching your cluster:
kind load docker-image shop-orders-api:training
# minikube users can use: minikube image load shop-orders-api:training
kubectl apply -f k8s/base/namespace.yaml
kubectl apply -f k8s/base/rbac.yaml -f k8s/base/app.yaml
kubectl -n training rollout status deployment/orders-api
kubectl -n training port-forward service/orders-api 8080:80
```

In another terminal, use the same `curl` examples above. If you edit the
ConfigMap, restart the Deployment to apply changed environment variables:
`kubectl -n training rollout restart deployment/orders-api`.

### Optional local containers

```bash
docker compose up --build
```

The API is available at `http://localhost:8080`; Java metrics demo at
`http://localhost:8081`; Prometheus at `http://localhost:9090`; and Grafana at
`http://localhost:3000`. The sample scrape config is in
[`monitoring/prometheus.yml`](monitoring/prometheus.yml). Compose provisions
Grafana's Prometheus datasource and dashboards. Follow the [Grafana guide](training/grafana-guide.md)
and [Java metrics and alerts guide](training/java-grafana-guide.md) for setup
and hands-on exercises.

To start the optional local Splunk demo, first read and accept the current
Splunk license and General Terms as described in
[the Splunk guide](training/splunk-guide.md). Then start only its Compose
service with a temporary password of at least 8 printable ASCII characters:

```bash
printf 'Enter a temporary Splunk demo password: '
read -s -r SPLUNK_PASSWORD
printf '\n'
export SPLUNK_PASSWORD
docker compose -f compose.yaml -f compose.splunk.yaml \
  --profile splunk up -d splunk
unset SPLUNK_PASSWORD
```

Open [http://localhost:8001](http://localhost:8001) after the container
finishes starting. Splunk is configured in `compose.splunk.yaml` and does not
start with the default `docker compose up`. The
[Splunk guide](training/splunk-guide.md) describes how to configure HEC and
enable direct log forwarding for the Docker Compose API, or batch-forward
Kubernetes logs using [`scripts/forward_logs_to_splunk.py`](scripts/forward_logs_to_splunk.py).

## Project map

| Area | Training material |
|---|---|
| Application and Python | [`app/main.py`](app/main.py), [`tests/test_app.py`](tests/test_app.py) |
| Containers and CI/CD | [`Dockerfile`](Dockerfile), [`compose.yaml`](compose.yaml), [`.github/workflows/ci.yml`](.github/workflows/ci.yml) |
| Kubernetes, networking, RBAC | [`k8s/`](k8s/) |
| Helm | [`helm/orders/`](helm/orders/) |
| Jsonnet / libsonnet | [`jsonnet/`](jsonnet/) |
| Prometheus and Grafana | [`monitoring/`](monitoring/) |
| Splunk SPL and dashboard | [`splunk/orders.spl`](splunk/orders.spl), [`splunk/orders-api-dashboard.xml`](splunk/orders-api-dashboard.xml) |
| Spinnaker | [`spinnaker/pipeline.json`](spinnaker/pipeline.json) |
| Pulumi / AWS and local providers | [`infra/pulumi/`](infra/pulumi/), [`infra/pulumi-docker/`](infra/pulumi-docker/), [`infra/pulumi-kubernetes/`](infra/pulumi-kubernetes/) |
| Bash, Linux, and networking | [`scripts/`](scripts/), [`scripts/forward_logs_to_splunk.py`](scripts/forward_logs_to_splunk.py) |
| Guided exercises and incident data | [`training/`](training/) |

## Suggested training sequence

Work through [the lab guide](training/labs.md) in order. For the Kubernetes
debugging module, follow the hands-on
[Kubernetes Debugging guide](training/kubernetes-debugging-guide.md). The labs
also include guides for [K9s](training/k9s-guide.md), [Production Debugging and
Incident Management](training/production-debugging-guide.md),
[Spinnaker](training/spinnaker-guide.md),
[Bash Scripting](training/bash-scripting-guide.md),
[Splunk](training/splunk-guide.md),
[Jsonnet / libsonnet](training/jsonnet-guide.md),
[Pulumi](training/pulumi-guide.md), [AWS Basics](training/aws-basics-guide.md),
[Python](training/python-guide.md),
[Authentication & Authorization](training/authentication-authorization-guide.md),
[Prometheus](training/prometheus-guide.md), [Grafana](training/grafana-guide.md),
[Java metrics, dashboards, and alerts](training/java-grafana-guide.md),
[Networking](training/networking-guide.md), and
[Apache Flink](training/flink-guide.md).
They provide a safe path for every topic in the curriculum, plus optional
discussion/simulation exercises for Spark, Go, Rust, Datadog, and
multi-repository operations.

The intended pattern is:

1. Make one change or inject one failure.
2. Observe symptoms with logs, metrics, events, and probes.
3. Form and test a hypothesis before changing anything else.
4. Recover service, verify behavior, and write a short incident summary.

The repository catalog in [`training/repo-catalog.csv`](training/repo-catalog.csv)
is a synthetic inventory for practicing component ownership and cross-repository
impact analysis. It is not a set of actual repositories.

## Important limitations

- The sample Kubernetes manifests use a `training` namespace and one replica.
- The Spinnaker pipeline is a teaching skeleton; its account, registry, artifact,
  and deployment details must be adapted to a disposable environment.
- The Pulumi AWS example provisions a private S3 bucket with security controls
  and a short-retention CloudWatch log group, plus an SQS queue for messaging.
  It is not run by CI or by `make`; review cost, permissions, and cleanup
  before deployment.
- The API, dashboards, and policies are intentionally simplified. Use the labs
  to identify what would need to change before production use.
