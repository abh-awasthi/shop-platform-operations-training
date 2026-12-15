# Grafana: Install, Connect Prometheus, and Build Dashboards

This guide sets up Grafana alongside the repository's existing Prometheus and
orders API containers. It provisions the Prometheus datasource and orders
dashboard automatically, then walks through making requests, reading panels,
building another panel, and stopping the local lab. The same Compose stack also
provisions a Java metrics dashboard; use the
[Java metrics, dashboards, and alerts guide](java-grafana-guide.md) for its
synthetic workload and alert exercises.

> **Local lab only:** Grafana, Prometheus, and the sample API are not configured
> for production security. Grafana is bound to the local machine on port 3000;
> do not expose these services to the public internet or use real customer data.

## What Grafana does

Grafana visualizes and explores data from data sources. In this lab:

- The order API exposes two Prometheus counters at `/metrics`.
- Prometheus scrapes the API every 15 seconds and stores time-series samples.
- Grafana queries Prometheus and presents the results in dashboard panels.

```text
orders-api /metrics -> Prometheus (scrape/store) <- Grafana (query/view)
                              :9090                       :3000
```

Grafana does not collect the application's metrics itself. Prometheus is the
datasource; Grafana queries it. The example dashboard includes:

1. **Orders accepted (last 5m):** estimated accepted orders over rolling
   five-minute windows.
2. **HTTP errors (last 5m):** estimated HTTP error responses over rolling
   five-minute windows.
3. **Orders API scrape status:** `UP` when Prometheus can scrape the endpoint,
   `DOWN` when the scrape fails.
4. **HTTP error rate:** approximate errors per second, averaged over five
   minutes.

The app's counters are in memory and reset when its process restarts. The app
does not expose request latency histograms, so this dashboard cannot show
percentile latency.

## 1. Prerequisites

You need:

- Docker Desktop or another local Docker Engine.
- Docker Compose v2 (`docker compose`).
- A terminal in the project root and a browser.

Check Docker:

```bash
cd /path/to/Training
docker info
docker compose version
```

If Docker is not running, start Docker Desktop and wait for it to be ready.
This lab runs Grafana in a container, so you do not need to install Grafana
directly on your host. The Compose project pins the Grafana image version.
For alternative installation methods, see the
[official Grafana Docker documentation](https://grafana.com/docs/grafana/latest/setup-grafana/installation/docker/).

## 2. Understand the project setup

The relevant files are:

- [`../compose.yaml`](../compose.yaml): runs the API, Java metrics demo,
  Prometheus, and Grafana on one private Docker Compose network.
- [`../monitoring/prometheus.yml`](../monitoring/prometheus.yml): tells
  Prometheus to scrape `orders-api:8080/metrics`.
- [`../monitoring/grafana/provisioning/datasources/prometheus.yml`](../monitoring/grafana/provisioning/datasources/prometheus.yml):
  configures the Prometheus datasource.
- [`../monitoring/grafana/provisioning/dashboards/dashboards.yml`](../monitoring/grafana/provisioning/dashboards/dashboards.yml):
  tells Grafana where to load provisioned dashboards.
- [`../monitoring/grafana-dashboard.json`](../monitoring/grafana-dashboard.json):
  defines the example dashboard and its panels.
- [`../monitoring/java-app-dashboard.json`](../monitoring/java-app-dashboard.json):
  defines the Java metrics dashboard. Follow the
  [Java metrics guide](java-grafana-guide.md) for its synthetic traffic and
  alert exercises.

The datasource URL is `http://prometheus:9090`, not `http://localhost:9090`.
Grafana runs in a container, so `localhost` inside Grafana would mean the
Grafana container itself. Compose DNS resolves the service name `prometheus`
on the shared network.

The dashboard references datasource UID `prometheus`, which matches the UID
in the provisioned datasource file. Keeping these identifiers aligned lets
Grafana load the dashboard without asking you to select a datasource manually.

## 3. Start all services

From the repository root, build the API and start all Compose services:

```bash
docker compose up --build -d
docker compose ps
```

The first run downloads the Prometheus and Grafana images and builds the API
image. Check the API and Prometheus:

```bash
curl -i http://localhost:8080/healthz
curl -i http://localhost:8080/metrics
curl -i http://localhost:9090/-/healthy
```

Open Grafana at [http://localhost:3000](http://localhost:3000). On first login,
use the local Grafana default credentials `admin` / `admin` and set a new
local lab password when prompted. This default is only for the loopback-bound
training instance; do not use it for an internet-facing or shared Grafana
deployment.

If port 3000 is already in use, stop the other local service or change the
host-side port mapping in `compose.yaml`. The container still listens on
port 3000.

## 4. Verify the Prometheus datasource

The datasource is provisioned automatically. In Grafana:

1. Open **Connections → Data sources**.
2. Select **Prometheus**.
3. Confirm the URL is `http://prometheus:9090`.
4. Use **Save & test** if shown; the connection should succeed.

You can also inspect the provisioned source configuration in
[`../monitoring/grafana/provisioning/datasources/prometheus.yml`](../monitoring/grafana/provisioning/datasources/prometheus.yml).
Do not use `localhost:9090` in Grafana's container network.

Check Prometheus independently at [http://localhost:9090/targets](http://localhost:9090/targets).
The `orders-api` target must be `UP` before dashboards can show API metrics.

## 5. Open and read the example dashboard

Open **Dashboards → Browse → Training → Shop Platform Training - Orders API**.
If it does not appear immediately, refresh the dashboard list after Grafana
has finished starting.

Set the time range to **Last 15 minutes** or **Last 1 hour** and confirm the
dashboard refresh is enabled. The provisioned dashboard refreshes every 15
seconds.

Interpret the panels:

- A rising accepted-orders line means the counter increased during those
  windows. With no traffic, it should remain at zero.
- An HTTP-error line rises after a request receives a 4xx or 5xx response.
- Scrape status reports whether Prometheus can reach and parse the metrics
  endpoint; it does not prove all application operations are healthy.
- Error rate may appear as zero or have sparse points in a low-traffic lab.
  Range queries need multiple scrapes and sufficient time in the selected
  range.

Generate one valid request and one invalid request in a terminal:

```bash
curl -i -X POST http://localhost:8080/orders \
  -H 'Content-Type: application/json' \
  -d '{"customer":"Ada","item":"book","quantity":2}'

curl -i -X POST http://localhost:8080/orders \
  -H 'Content-Type: application/json' \
  -d '{"customer":"Ada","item":"book","quantity":true}'
```

The first should return 201 and increment `orders_created_total`; the second
should return 400 and increment `http_errors_total`. Wait for at least two
Prometheus scrape intervals, then inspect the dashboard. The rolling five
minute panels represent estimated changes over the time window, not raw
cumulative totals.

## 6. Explore the dashboard queries

The dashboard panels use PromQL:

```promql
increase(orders_created_total{job="orders-api"}[5m])
increase(http_errors_total{job="orders-api"}[5m])
up{job="orders-api"}
rate(http_errors_total{job="orders-api"}[5m])
```

`increase` estimates counter growth in the range. `rate` estimates average
per-second growth. `up` is a Prometheus-generated metric: `1` means the last
scrape succeeded, `0` means it failed. See the
[Prometheus guide](prometheus-guide.md) for a deeper explanation of scraping,
PromQL, counters, and troubleshooting.

To inspect or edit a panel:

1. Open the panel menu and choose **Edit**.
2. Review the query, datasource, legend, unit, and visualization.
3. Use **Run queries** / **Apply** to preview results.
4. Save the dashboard if you want to keep UI edits.

Provisioned dashboard files are the source of truth for this Compose lab. A
manual UI edit may be overwritten or become out of sync when the JSON file is
updated. For a durable change, edit `monitoring/grafana-dashboard.json`, keep
panel IDs unique, validate the JSON, and restart or reprovision Grafana as
needed. Avoid editing datasource files from the UI; they are provisioned from
the repository.

## 7. Build an example panel

Create a panel for the current cumulative number of accepted orders:

1. Select **Add → Visualization** from the dashboard.
2. Choose the **Prometheus** datasource.
3. Enter:

   ```promql
   orders_created_total{job="orders-api"}
   ```

4. Choose **Stat** as the visualization.
5. Set the title to **Accepted orders (process total)**.
6. Apply and save the dashboard.

The value is process-local and resets when the API container restarts. Do not
confuse it with a durable lifetime total. For a trend panel, use
`increase(orders_created_total{job="orders-api"}[5m])` and a time-series
visualization instead.

Add a second panel for API scrape status if practicing visualization:

```promql
up{job="orders-api"}
```

Choose **Stat**, set value mappings `1 → UP` and `0 → DOWN`, and use clear
colors. A missing series can mean no recent scrape or no matching target; it
is different from a sample whose value is zero.

### Dashboard design exercise

Design a one-screen operational dashboard:

- **Availability:** `up{job="orders-api"}` as a clear stat.
- **Successful work:** accepted-order increase over a time range.
- **Errors:** HTTP-error increase and/or rate.
- **Context:** add panel descriptions that state the query meaning and metric
  limitations.

Use readable units, honest titles, an appropriate time range, and legends that
explain each series. Avoid customer names, order IDs, request IDs, or any
high-cardinality values as metric labels. This API has no latency histogram;
do not invent latency panels from metrics that are not exported.

## 8. Add an alert rule (optional)

For a learning exercise, draft a Grafana-managed alert that fires if
`up{job="orders-api"}` remains zero for one minute. Before saving, identify:

- Evaluation interval and pending period.
- What happens if there is no data rather than a zero-valued series.
- Who should be notified and which contact point they own.
- Whether a short local interruption should page anyone.

Do not configure email, chat, or external contact points with personal or
production endpoints for this lab. A rule without a tested contact point does
not prove notifications work. The Prometheus guide separately explains the
difference between recording/alert rules and Alertmanager delivery.

## 9. Troubleshooting

| Symptom | Check |
|---|---|
| Browser cannot open port 3000 | `docker compose ps`, Grafana logs, and host port conflict |
| Login fails | Confirm the local container is new or use the password you set at first login |
| Datasource test fails | Check Prometheus is running and URL is `http://prometheus:9090` |
| Dashboard missing | Check Grafana startup logs and dashboard provisioning file mounts |
| No metrics panels | Check Prometheus `/targets`, time range, job label, and metric names |
| Scrape status DOWN | Check `orders-api` container, `/metrics`, and Compose service networking |
| Rolling increase is empty/flat | Wait for multiple scrapes and generate requests inside the selected range |

Inspect service state and logs:

```bash
docker compose ps
docker compose logs --tail=100 grafana prometheus orders-api
curl -i http://localhost:8080/metrics
curl -i http://localhost:9090/-/healthy
```

If you change provisioning YAML or dashboard JSON, validate the YAML/JSON
syntax and review Grafana's logs. Make one change at a time.

## 10. Stop or reset the lab

Stop and remove the local containers and network:

```bash
docker compose down
```

The `grafana-data` named volume preserves Grafana's local database, including
the admin password you set. Starting the lab again reuses it. Prometheus in
this Compose setup has no persistent data volume, so its time series are
disposable.

To completely reset only this repository's local Grafana lab, remove its
Compose volume as well:

```bash
docker compose down -v
```

This permanently removes Grafana's saved local state and dashboard edits for
this Compose project. Confirm that is what you want before running it. It does
not delete Docker images or affect cloud resources.

## Completion checklist

- [ ] Start Grafana, Prometheus, and the API with Docker Compose.
- [ ] Log in and verify the provisioned Prometheus datasource.
- [ ] Open the provisioned dashboard and explain each of its four panels.
- [ ] Generate valid and invalid API requests and observe the related panels.
- [ ] Build a stat panel using PromQL and explain its process-local limitation.
- [ ] Diagnose a target outage using Grafana, Prometheus, and container logs.
- [ ] Stop the lab and explain which data is persistent and how to reset it.

Continue with the [Networking lab](labs.md) after completing Grafana.
