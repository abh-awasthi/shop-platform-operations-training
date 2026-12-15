# Java App Metrics, Grafana Dashboards, and Prometheus Alerts

This lab adds a small Java 21 HTTP service to the local Compose stack. It
generates bounded synthetic traffic and JVM metrics so you can explore
dashboards and trigger example Prometheus alerts without an external service,
account, or real customer data.

> **Training only:** the service uses in-memory counters and synthetic
> observations. Grafana and Prometheus are unauthenticated lab tools. They are
> for local use only and must not be exposed to the public internet.

## What you will build

```text
Java demo :8081/metrics -> Prometheus :9090 <- Grafana :3000
```

- Java exposes an HTTP health check, a small work endpoint, and Prometheus text
  metrics.
- A background simulator creates one synthetic observation every two seconds.
- Prometheus scrapes Java every 15 seconds and evaluates four sample alert
  rules.
- Grafana provisions a Java dashboard with traffic, errors, request duration,
  heap, threads, and queue depth panels.

No third-party Java libraries are required. The Dockerfile compiles the Java
source using the JDK 21 container image and runs it using a JRE 21 image.

## 1. Start the stack

From the project root:

```bash
docker compose up --build -d
docker compose ps
```

The first start builds the Java image and may download container images. Verify
the Java endpoint and its metrics:

```bash
curl -i http://localhost:8081/healthz
curl -sS http://localhost:8081/metrics
```

The metrics response should include names such as:

- `training_http_requests_total`
- `training_http_request_duration_seconds_bucket`
- `training_jvm_memory_used_bytes`
- `training_jvm_memory_max_bytes`
- `training_jvm_threads_live`
- `training_demo_queue_depth`
- `training_demo_events_total`

The service is published on `127.0.0.1:8081`; it is not exposed on a public
interface. The app does not persist data. Request counters reset when the
container restarts.

## 2. Verify Prometheus scraping

Open [Prometheus Targets](http://localhost:9090/targets). Confirm that both
`orders-api` and `java-metrics` targets are **UP**.

In the Prometheus expression browser, run:

```promql
up{job="java-metrics"}
```

Expected value: `1`. Then inspect the increasing synthetic request counter:

```promql
training_http_requests_total{job="java-metrics"}
```

The job label identifies which configured scrape job produced a sample.
Prometheus adds the job and instance labels to each scraped metric.

## 3. Open the Java dashboard

Open [Grafana](http://localhost:3000), sign in with the local Grafana account
you established for the lab, then browse:

**Dashboards → Browse → Training → Java App Training - Metrics and Alerts**

If needed, the initial local Grafana login is `admin` / `admin`; Grafana
requires you to change the password on first login. The dashboard is
provisioned from [`../monitoring/java-app-dashboard.json`](../monitoring/java-app-dashboard.json)
and the Prometheus datasource from
[`../monitoring/grafana/provisioning/datasources/prometheus.yml`](../monitoring/grafana/provisioning/datasources/prometheus.yml).

The dashboard panels show:

1. **Java target:** Prometheus scrape availability (`1` UP, `0` DOWN).
2. **Java HTTP request rate:** request rate split by HTTP status.
3. **Java HTTP error ratio:** fraction of measured requests returning 500.
4. **Request duration p50 / p95:** estimates based on a Prometheus histogram.
5. **JVM heap used:** heap bytes used divided by max heap bytes.
6. **Live JVM threads:** JVM's live thread count.
7. **Synthetic queue depth:** a gauge which can be raised for the alert
   exercise.
8. **Synthetic events:** successful and failed demo events per second.

Select **Last 15 minutes** or **Last 1 hour** if a panel has too little
history. Synthetic observations are intentionally generated regularly so
panels become useful soon after the first scrape. Histogram quantiles are
approximate and become less representative with a low sample count. These
training metrics are not a production Java instrumentation library.

## 4. Generate real endpoint observations

`/work` records an observation in the same counters and histogram as the
background simulator. Generate a successful request:

```bash
curl -i 'http://localhost:8081/work'
```

Generate a simulated HTTP error:

```bash
curl -i 'http://localhost:8081/work?outcome=error'
```

Generate a slow observation (delay is clamped to at most five seconds):

```bash
curl -i 'http://localhost:8081/work?delayMs=1200'
```

Wait for the next Prometheus scrape and refresh Grafana. Compare the rate and
error panels before and after the requests. Labels are deliberately limited to
the fixed route and status code; do not put arbitrary URLs, user input, or IDs
in metric labels.

## 5. Understand the alert rules

The sample rules live in
[`../monitoring/alert-rules.yml`](../monitoring/alert-rules.yml) and are loaded
by [`../monitoring/prometheus.yml`](../monitoring/prometheus.yml). Prometheus
evaluates:

| Alert | Condition | Pending period |
|---|---|---:|
| `JavaMetricsTargetDown` | Java scrape target is down | 30 seconds |
| `JavaAppHighErrorRate` | 5-minute error ratio exceeds 20%, with enough request traffic | 1 minute |
| `JavaAppHighP95Latency` | Estimated 5-minute p95 duration exceeds 750 ms | 1 minute |
| `JavaDemoQueueDepthHigh` | Synthetic queue depth stays above 50 | 30 seconds |

View alert state at [Prometheus Alerts](http://localhost:9090/alerts). The
states progress through **Inactive**, **Pending**, and **Firing**. Prometheus
evaluates these rules, but this lab does not configure Alertmanager or
notification destinations. A firing rule does not mean an email, page, or chat
notification was delivered.

## 6. Trigger the demo alerts

The app provides three bounded demo scenarios. Each lasts up to five minutes
and only changes synthetic observations:

### High error rate

```bash
curl -i 'http://localhost:8081/demo/trigger?scenario=errors'
```

The simulator makes most generated requests fail. Watch the error ratio and
request rate, then check `JavaAppHighErrorRate` in Prometheus. The alert uses a
5-minute rate window plus a 1-minute pending period, so allow a few minutes
for it to fire.

### High latency

```bash
curl -i 'http://localhost:8081/demo/trigger?scenario=slow'
```

The synthetic request duration moves above the p95 threshold. Watch the
duration panel and `JavaAppHighP95Latency`. Allow the 5-minute range and
pending period to accumulate.

### High queue depth

```bash
curl -i 'http://localhost:8081/demo/trigger?scenario=queue'
```

The queue gauge stays above 50. `JavaDemoQueueDepthHigh` should transition to
**Pending**, then **Firing** after the configured 30 seconds.

Try one scenario at a time. Since Prometheus retains recent samples, an
error/latency alert can remain active until its range window and pending
period clear. Wait for the alert to return to **Inactive** before triggering
another scenario. To clear the app's in-memory scenario and counters
immediately, restart only the demo service:

```bash
docker compose restart java-metrics
```

The target-down alert is tested separately by stopping and restoring the
service:

```bash
docker compose stop java-metrics
```

Wait for the target-down alert's 30-second pending period. Restore the service:

```bash
docker compose start java-metrics
```

Confirm the target returns to **UP** and the alert eventually returns to
**Inactive**.

## 7. Explore PromQL

Request rate by status:

```promql
sum by (status) (rate(training_http_requests_total{job="java-metrics"}[2m]))
```

Error ratio:

```promql
sum(rate(training_http_requests_total{job="java-metrics",status="500"}[5m]))
/
sum(rate(training_http_requests_total{job="java-metrics"}[5m]))
```

Estimated p95 request duration:

```promql
histogram_quantile(
  0.95,
  sum by (le) (rate(training_http_request_duration_seconds_bucket{job="java-metrics"}[5m]))
)
```

Heap usage ratio:

```promql
training_jvm_memory_used_bytes{job="java-metrics",area="heap"}
/
training_jvm_memory_max_bytes{job="java-metrics",area="heap"}
```

These queries help explain counters, gauges, histogram buckets, `rate`, and
`histogram_quantile`. A real service should generally use a maintained
instrumentation library and carefully chosen buckets, labels, and alert
thresholds.

## 8. Troubleshooting

| Symptom | Check |
|---|---|
| Java endpoint is unreachable | `docker compose ps` and `docker compose logs --tail=100 java-metrics` |
| `/healthz` works but dashboard is empty | Prometheus target status, dashboard time range, and scrape interval |
| Metrics do not advance | `docker compose logs java-metrics`; simulator should emit every 2 seconds |
| Java alert rules are missing | Prometheus logs and the `rule_files` mount/configuration |
| Alert is Pending but not Firing | Check its `for` duration and wait for the full query range |
| No notification arrives | No Alertmanager/contact point is configured in this lab |

## 9. Stop the lab

Stop and remove the Compose containers and network:

```bash
docker compose down
```

Grafana's local data remains in its named volume. Prometheus time-series data
and Java demo counters are disposable. To also delete the Grafana volume and
its saved local state:

```bash
docker compose down -v
```

Use the volume-removal command only when you intend to reset Grafana's local
state. No cloud resources are created.

## Completion checklist

- [ ] Start Java, Prometheus, and Grafana with Compose.
- [ ] Confirm Java health, metrics output, and Prometheus target status.
- [ ] Explain the eight dashboard panels and their data types.
- [ ] Generate a success, error, and delayed `/work` observation.
- [ ] Trigger the queue alert, then test error and latency scenarios.
- [ ] Stop and restore Java to observe the target-down alert.
- [ ] Explain why firing Prometheus alerts do not prove notifications work.
- [ ] Stop the lab and explain which state persists.
