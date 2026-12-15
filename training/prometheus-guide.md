# Prometheus: Install, Scrape, Query, and Troubleshoot

This guide installs Prometheus locally and connects it to the existing
`orders-api` example. The repository already exposes a Prometheus-compatible
`/metrics` endpoint and includes a scrape configuration and Docker Compose
service. You will start the app and Prometheus, confirm target health, generate
sample traffic, query time series with PromQL, and troubleshoot a failed
scrape.

> **Local lab only:** use Docker Desktop or another local Docker Engine. Do not
> expose the Prometheus UI or this unauthenticated sample API to the public
> internet. Prometheus has no authentication configured in this lab.

## What Prometheus does

Prometheus is a metrics monitoring and time-series database. On a configured
interval it **scrapes** HTTP endpoints that expose metrics, stores timestamped
samples, and lets you query those samples with PromQL.

```text
orders-api /metrics  <- Prometheus scrape every 15 seconds
       |                         |
       | counters                | stores samples and evaluates queries
       +------------------------> Prometheus UI :9090
```

In this project:

- The API exposes `orders_created_total` and `http_errors_total`.
- The app formats those values in Prometheus text exposition format at
  `/metrics`; no separate exporter is needed.
- `monitoring/prometheus.yml` defines the `orders-api` scrape job.
- Docker Compose gives Prometheus and the API a shared network. The target
  `orders-api:8080` is the Compose service DNS name and container port.
- Metrics are process-local counters. They reset when the API process restarts.

Prometheus is not a log database, an alert-notification destination, or a
replacement for application health checks. Prometheus can evaluate alert rules;
delivering notifications typically requires configuring Alertmanager, which
is not part of this lab.

## 1. Prerequisites

You need:

- Docker Desktop (or a local Docker Engine) running.
- Docker Compose v2 (`docker compose`).
- `curl` for requests and queries.
- A terminal in the project root.

Check Docker:

```bash
cd /path/to/Training
docker info
docker compose version
```

If `docker info` fails, start Docker Desktop and wait for it to become ready.
This lab runs Prometheus in a container, so you do not need to install
Prometheus directly on macOS or Windows. The Compose file uses the pinned
image `prom/prometheus:v2.53.0` and the checked-in scrape config. For current
installation options and release notes, see the
[official Prometheus installation documentation](https://prometheus.io/docs/prometheus/latest/installation/).

## 2. Inspect the existing integration

Review the two files before starting services:

- [`../monitoring/prometheus.yml`](../monitoring/prometheus.yml) defines a
  15-second scrape interval and the `orders-api` job.
- [`../compose.yaml`](../compose.yaml) starts the app, Prometheus, and Grafana
  on the same Docker network and publishes ports 8080, 9090, and 3000 locally.

The relevant scrape config is:

```yaml
global:
  scrape_interval: 15s

scrape_configs:
  - job_name: orders-api
    metrics_path: /metrics
    static_configs:
      - targets: ["orders-api:8080"]
```

The target is not `localhost:8080` from Prometheus's point of view. Inside the
Prometheus container, `localhost` means the Prometheus container itself.
Compose DNS resolves `orders-api` to the API container on their shared network.

Inspect the metric handler in [`../app/main.py`](../app/main.py). It returns
the current counters with `HELP` and `TYPE` comments. `orders_created_total`
increments when an order is accepted. `http_errors_total` increments when the
API sends an HTTP status of 400 or greater. These counters do not include
labels, histograms, latency measurements, or persistent state.

## 3. Start the API and Prometheus

From the project root:

```bash
docker compose up --build -d
docker compose ps
```

The first run downloads the Prometheus, Grafana, and Java demo images and
builds the API image. Wait until the API is healthy:

```bash
docker compose ps
curl -i http://localhost:8080/healthz
curl -i http://localhost:8080/metrics
```

The metrics endpoint should return HTTP 200 and lines resembling:

```text
# HELP orders_created_total Number of orders accepted.
# TYPE orders_created_total counter
orders_created_total 0
# HELP http_errors_total Number of error responses.
# TYPE http_errors_total counter
http_errors_total 0
```

The exact counter values may not be zero if you already sent requests since
starting the API.

Open the Prometheus expression browser at
[http://localhost:9090](http://localhost:9090). To verify the scrape, navigate
to **Status → Targets** or open
[http://localhost:9090/targets](http://localhost:9090/targets). The
`orders-api` target should show **UP**. Target health means Prometheus can
fetch and parse the endpoint; it does not prove that the application is
functionally correct.

Check target health from the API as well:

```bash
curl -sS 'http://localhost:9090/api/v1/targets' \
  | python3 -c 'import json,sys; data=json.load(sys.stdin); [print(t["labels"].get("job"), t["scrapeUrl"], t["health"], t.get("lastError", "")) for t in data["data"]["activeTargets"]]'
```

## 4. Generate sample metrics

Send a valid order. This should return HTTP 201 and increment
`orders_created_total`:

```bash
curl -i -X POST http://localhost:8080/orders \
  -H 'Content-Type: application/json' \
  -d '{"customer":"Ada","item":"book","quantity":2}'
```

Send an invalid order. This should return HTTP 400 and increment
`http_errors_total` without incrementing `orders_created_total`:

```bash
curl -i -X POST http://localhost:8080/orders \
  -H 'Content-Type: application/json' \
  -d '{"customer":"Ada","item":"book","quantity":true}'
```

Prometheus scrapes every 15 seconds, so wait at least one scrape interval
before expecting the newest values in Prometheus. For a range query such as
`increase(...[5m])`, wait for at least two scrape samples after traffic is
generated. The API's direct `/metrics` output changes immediately; Prometheus
only sees it on the next scrape.

## 5. Query metrics with PromQL

In the Prometheus UI, enter a query and select **Execute**. Use **Graph** (or
the graph view available in your Prometheus version) to see samples over time.

Start with scrape health:

```promql
up{job="orders-api"}
```

`up` is a built-in scrape metric. `1` means the latest scrape succeeded; `0`
means it failed.

Read the current counter values:

```promql
orders_created_total{job="orders-api"}
http_errors_total{job="orders-api"}
```

Calculate how much the counters changed during the last five minutes:

```promql
increase(orders_created_total{job="orders-api"}[5m])
increase(http_errors_total{job="orders-api"}[5m])
```

Estimate the average error-counter increase per second over five minutes:

```promql
rate(http_errors_total{job="orders-api"}[5m])
```

`increase` and `rate` are designed for counters and account for counter
resets when there are enough samples. `rate` returns a per-second average;
`increase` estimates the total increase across the selected range. A short
training session may have too few samples for useful range values; generate
traffic, wait for scrapes, and widen the range if needed.

Inspect automatically attached scrape labels:

```promql
orders_created_total
```

The time series should include labels such as `job="orders-api"` and an
`instance` identifying the scrape target. Labels let you select and aggregate
series. Avoid labels with unbounded values such as customer names, order IDs,
request IDs, or raw URLs: each unique label set creates another time series
and can cause high-cardinality storage and memory use.

This sample exposes two counters only. It has no request-duration histogram,
so Prometheus cannot answer latency percentile questions from these metrics.

## 6. Understand metric types and scrape behavior

- **Counter:** cumulative value that normally increases and may reset when
  the process restarts. Examples: `orders_created_total`,
  `http_errors_total`.
- **Gauge:** value that can go up or down, such as a queue depth or current
  temperature. The sample does not currently expose a gauge.
- **Histogram:** observations bucketed by value, commonly used for request
  latency and size. The sample does not currently expose one.
- **Summary:** client-side observation quantiles; not exposed by the sample.

Prometheus identifies a time series by its metric name and full label set.
Scrapes are periodic, so very brief changes between scrapes may not be
observed. The API counters are in memory: after an app restart their raw value
starts over. Use `rate` or `increase` for counters rather than subtracting two
raw samples yourself.

The scrape interval is 15 seconds. Shortening it increases scrape frequency
and storage volume; choose intervals based on the monitoring need, not just
because a shorter interval seems more responsive.

## 7. Troubleshoot a failed scrape

If the target is **DOWN**, use this sequence:

1. Confirm the API responds on the host:

   ```bash
   curl -i http://localhost:8080/metrics
   ```

2. Check both container states and logs:

   ```bash
   docker compose ps
   docker compose logs --tail=100 orders-api prometheus
   ```

3. Check that the scrape target is the Compose service name
   `orders-api:8080`, not `localhost:8080`.
4. Confirm both services are attached to the `training` Compose network:

   ```bash
   docker network inspect training_training
   ```

   Compose may name the network differently if the project directory or
   `COMPOSE_PROJECT_NAME` differs. Use `docker compose ps` and
   `docker network ls` to find the actual network name.
5. Inspect **Status → Targets** and read the target's `Last scrape` and
   `Error` fields.
6. If the YAML was edited, inspect the Prometheus container logs and validate
   the configuration before restarting.

Common causes:

| Symptom | Likely check |
|---|---|
| Prometheus UI does not open | Container state, port 9090 conflict, Compose logs |
| Target is DOWN, host `/metrics` works | Compose DNS/network, wrong target port or path |
| Target is UP, query has no result | Metric name/label selector, wait for a scrape, inspect `/metrics` |
| Counter value resets | API process/container restarted; its counters are in memory |
| `increase` is empty or zero | Not enough samples, no changes during range, or wrong time range |
| Prometheus reports config error | YAML indentation, target syntax, mounted file path |

When diagnosing, change one thing at a time and recheck target health.

## 8. Optional lab: observe a scrape failure and recovery

This lab intentionally stops the local API container. It affects only this
local Compose project, not the source configuration. Note the original
containers are running before starting:

```bash
docker compose ps
docker compose stop orders-api
```

Wait up to two scrape intervals, then refresh **Status → Targets**. The target
should become **DOWN** and `up{job="orders-api"}` should become `0`. The last
scrape error should indicate that Prometheus cannot reach the endpoint.

Restore the service:

```bash
docker compose start orders-api
docker compose ps
```

Wait for the API health check and the next Prometheus scrape. The target should
return to **UP** and the `up` query to `1`. Confirm:

```bash
curl -i http://localhost:8080/healthz
curl -i http://localhost:8080/metrics
```

Do not delete or recreate resources outside this Compose project during this
exercise.

## 9. Optional alert-rule design

The current configuration does not load alert rules and does not configure
Alertmanager. As a paper/design exercise, an alert for an unavailable target
could use an expression like:

```yaml
groups:
  - name: orders-api
    rules:
      - alert: OrdersApiTargetDown
        expr: up{job="orders-api"} == 0
        for: 1m
        labels:
          severity: warning
        annotations:
          summary: Orders API scrape target is down
```

Before deploying rules, define who receives the alert, what action is expected,
and how to avoid noisy pages for transient failures. Prometheus evaluates a
rule; Alertmanager routing and notification configuration are separate work.
Do not claim an alert notification works until the complete delivery path has
been configured and tested.

## 10. Stop the local lab

When finished, stop and remove the containers and Compose network:

```bash
docker compose down
```

This Compose setup does not declare a persistent Prometheus data volume, so
local time-series data is disposable and may be lost when the container is
removed. Grafana's local database is kept in the `grafana-data` volume. Use
`docker compose down -v` only if you intend to delete that local Grafana state
as well. Docker images remain cached. No cloud resources are created.

## Completion checklist

- [ ] Explain which process scrapes `/metrics` and at what interval.
- [ ] Confirm the `orders-api` target is UP in Prometheus.
- [ ] Generate a valid order and an invalid order; identify which counters
  change.
- [ ] Query `up`, raw counters, `increase`, and `rate`.
- [ ] Explain the target's `job` and `instance` labels.
- [ ] Explain why the sample cannot answer latency-percentile questions.
- [ ] Stop and restore the API container and observe target recovery.
- [ ] Stop the Compose lab and record what evidence you collected.

Continue with the [Grafana lab](labs.md) to visualize Prometheus metrics.
