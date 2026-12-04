# Splunk for Application Operations

This guide covers running a local Splunk Enterprise demo, sending the sample
orders API logs to Splunk, searching and charting events, and creating alerts.
The API always writes JSON-formatted request logs to stdout. The Docker Compose
configuration can also send those events directly to Splunk HEC; Kubernetes
logs can be batch-forwarded from the host with the included helper script.

> **Use an approved training Splunk environment.** Do not send customer data,
> credentials, tokens, or production logs to an unapproved index. The local
> Docker setup and forwarding paths in this guide are for training, not
> production log collection.

## 1. Understand the sample log format

The API uses Python's HTTP server logging hook to print one JSON object per
request. A representative record looks like:

```json
{"level":"INFO","message":"\"POST /orders HTTP/1.1\" 201 -","client":"127.0.0.1"}
```

The application currently emits fields:

| Field | Meaning |
|---|---|
| `level` | Always `INFO` for the HTTP server request log in this sample. |
| `message` | HTTP method, request path, protocol, status code, and response size formatted as text. |
| `client` | Client IP address as seen by the application. |
| `_time` | Splunk's event timestamp, assigned during ingestion or parsing. |

Important limitation: the HTTP status code is embedded in `message`; it is not
a separate `status` field. A `400` response is not logged with `level=ERROR`;
the sample's request logger always sets `level` to `INFO`. Do not search this
sample's logs for `level=ERROR` and expect to find failed HTTP responses.

The API also exposes Prometheus counters at `/metrics`, but those metrics are
not automatically included in request logs. Use the monitoring stack for those
metrics, or create a separate approved metrics-to-Splunk integration if that
is part of your environment.

## 2. Start Splunk locally with Docker

The official `splunk/splunk` image can run a local Splunk Enterprise instance.
This uses local Docker resources and is intended for demo data only. It can
consume substantial memory, so confirm Docker Desktop has enough resources
before starting it. The image is currently available for `linux/amd64`; on an
Apple Silicon Mac, this Compose service uses Docker's architecture emulation,
which may be slow and consume additional resources.

Before running the container:

1. Read the current [Splunk General Terms](https://www.splunk.com/en_us/legal/splunk-general-terms.html)
   and the license terms presented by Splunk.
2. Start the container only if you accept those terms. The environment
   variables below explicitly record that acceptance.
3. Use a temporary demo password with at least 8 printable ASCII characters.
   Do not reuse a work, personal, or production password. Users with access to
   the local Docker daemon can inspect container configuration, including its
   environment, so this is not a suitable credential-handling pattern for
   shared or production systems.

Check Docker first:

```bash
docker info --format 'Docker server: {{.ServerVersion}}'
```

From the project directory, enter a temporary password of at least 8 printable
ASCII characters without echoing it to the terminal, then start only the
Splunk service:

```bash
cd /path/to/Training
printf 'Enter a temporary Splunk demo password: '
read -s -r SPLUNK_PASSWORD
printf '\n'
export SPLUNK_PASSWORD
docker compose -f compose.yaml -f compose.splunk.yaml \
  --profile splunk up -d splunk
unset SPLUNK_PASSWORD
```

The password is supplied through the current shell environment rather than
saved in the Compose file or a `.env` file. Do not type the password directly
into the command line. Supply it when creating the container; Compose status,
logs, stop, and start commands do not need the variable after creation.

The host port `8001` maps to Splunk's container port `8000`. This keeps it
separate from the app on host port `8080`. The port is bound to the local
loopback interface so the demo UI is not intentionally published on other
network interfaces. The named Docker volume
`training-splunk-data` stores Splunk data under `/opt/splunk/var` across
container restarts. The image tag `latest` can change; for a repeatable team
setup, select and document a specific image version supported by your
environment. The `splunk` Compose profile keeps Splunk out of the default
`docker compose up` so it does not start unexpectedly. The separate
`compose.splunk.yaml` file also keeps the password requirement out of the
default Compose configuration.

The first start can take several minutes. Check the container and follow its
startup logs:

```bash
docker compose -f compose.yaml -f compose.splunk.yaml \
  --profile splunk ps splunk
docker compose -f compose.yaml -f compose.splunk.yaml \
  logs --tail=40 splunk
docker compose -f compose.yaml -f compose.splunk.yaml logs -f splunk
```

Stop following logs with Ctrl+C; this does not stop the container. When startup
is complete, open [http://localhost:8001](http://localhost:8001) and sign in
with username `admin` and the temporary password entered above. If startup
fails, inspect the full logs with:

```bash
docker compose -f compose.yaml -f compose.splunk.yaml logs splunk
```

Keep Splunk running while completing the search exercises. To stop it:

```bash
docker compose -f compose.yaml -f compose.splunk.yaml \
  --profile splunk stop splunk
```

To start the existing container later:

```bash
docker compose -f compose.yaml -f compose.splunk.yaml \
  --profile splunk start splunk
```

To remove the stopped container while retaining its data volume:

```bash
docker compose -f compose.yaml -f compose.splunk.yaml \
  --profile splunk rm splunk
```

Only if you intentionally want to permanently delete the demo's stored data,
remove the volume after removing the container:

```bash
docker volume rm training-splunk-data
```

## 3. Ingest events into Splunk

The repository does not include Splunk credentials. Starting the container
provides Splunk Web, but it does not automatically collect logs from Kubernetes
or the host. For a shared or managed environment, ask the Splunk/platform
administrator for:

- The approved training index name
- The configured source type
- The supported ingestion method, such as a managed Kubernetes log collector
  or an approved HTTP Event Collector (HEC) endpoint
- Whether JSON fields are extracted automatically at search time or ingestion
  time
- Retention and access rules for the training index

For this project running in Kubernetes, the source logs can be inspected with:

```bash
kubectl logs deployment/orders-api -n training --tail=100
```

A platform-managed collector can forward container stdout to Splunk. Prefer
that over manually copying or repeatedly forwarding logs. Do not put Splunk
tokens in shell history, manifests, source files, screenshots, or this guide.
Use your organization's secret-management and log-forwarding procedures.

### Direct app-to-Splunk HEC with Docker Compose

The API can optionally send each HTTP request log to Splunk HEC while still
writing the same record to container stdout. HEC forwarding is enabled only
when `SPLUNK_HEC_TOKEN` is configured. The API submits events to a bounded
in-memory queue so a network request does not block the HTTP handler. Delivery
failures and a full queue are reported to stderr; they do not fail the API
request. The queue is not durable, so queued events may be lost if the
container stops.

This direct mode is for the Docker Compose app. The API container and Splunk
container share the Compose network, so the API sends to
`https://splunk:8088/services/collector/event` without publishing HEC to the
host. The `splunk` hostname is Docker Compose service discovery.

#### Configure HEC

In Splunk Web at `http://localhost:8001`:

1. Open **Settings → Data Inputs → HTTP Event Collector**.
2. Enable HEC and use port `8088`. Keep SSL enabled.
3. Create a token named, for example, `orders-api-compose-demo`.
4. Choose `main` as its default/allowed index and use sourcetype
   `shop:orders` if the wizard permits it.
5. Finish creating the token. Splunk displays the generated token; copy it at
   this point and keep it secret. The token value is a credential, not an
   account key required to run Splunk itself.

If a token value was lost, do not try to recover it from the guide or source
code. Disable or delete that token in the HEC token list, create a replacement,
and update the API container with the new value. Treat any token pasted into
chat, a ticket, source control, or a screenshot as exposed: disable it and
create a new one. Never add a real token to this repository.

#### Start the Compose API with HEC enabled

Stop any Kubernetes port-forward using local port `8080`. In the project
directory, enter the HEC token without echoing it and rebuild/start the
Compose API:

```bash
cd /path/to/Training
printf 'Splunk HEC token: '
read -s -r SPLUNK_HEC_TOKEN
printf '\n'
export SPLUNK_HEC_TOKEN

docker compose -f compose.yaml -f compose.splunk.yaml \
  up --build -d orders-api

unset SPLUNK_HEC_TOKEN
```

On Windows PowerShell, use a secure prompt for the token:

```powershell
cd C:\path\to\Training
$secureToken = Read-Host "Splunk HEC token" -AsSecureString
$env:SPLUNK_HEC_TOKEN = [System.Net.NetworkCredential]::new("", $secureToken).Password
try {
    docker compose -f compose.yaml -f compose.splunk.yaml `
      up --build -d orders-api
}
finally {
    Remove-Item Env:SPLUNK_HEC_TOKEN -ErrorAction SilentlyContinue
}
```

Splunk must already be running and healthy. The two containers use the same
Compose project network. The token is passed to the container as an environment
variable; it is not saved in the project files. Users with access to the local
Docker daemon can inspect container configuration, so use only a temporary demo
token and revoke it after the exercise.

Generate API request events:

```bash
curl -sS http://localhost:8080/healthz
curl -sS -X POST http://localhost:8080/orders \
  -H 'Content-Type: application/json' \
  -d '{"customer":"Training","item":"notebook","quantity":1}'
curl -sS http://localhost:8080/not-a-route
```

The API logs all three HTTP requests to stdout and asynchronously sends each
log event to HEC. Check local logs for delivery errors:

```bash
docker compose logs --tail=50 orders-api
```

Search in Splunk with a time range that includes the requests:

```spl
index=main sourcetype=shop:orders
| spath
| sort - _time
| table _time level client message
```

If events do not appear, confirm the token is enabled and allowed to write to
`main`, Splunk is healthy, and the API logs do not report
`splunk_hec_delivery_failed`. Restart the app with the token set if the
container was started without it:

```bash
docker compose -f compose.yaml -f compose.splunk.yaml \
  up --build -d --force-recreate orders-api
```

#### Stop direct forwarding

To disable HEC forwarding for the Compose API, recreate it without setting
`SPLUNK_HEC_TOKEN`:

```bash
docker compose -f compose.yaml -f compose.splunk.yaml \
  up -d --force-recreate orders-api
```

Revoke the demo token in Splunk when it is no longer needed.

### Local Kubernetes-to-Splunk batch demo

The local Kubernetes cluster and Splunk container do not forward logs to each
other automatically. This exercise uses the Splunk HTTP Event Collector (HEC)
and sends a bounded batch of logs from the host. This is separate from direct
Compose forwarding above. The existing Kubernetes Pod writes to stdout; it
does not send directly to the Docker-hosted Splunk container because that
container is not addressable from the cluster through the localhost-only HEC
proxy. This manual path is for training, not continuous or production log
collection.

#### How log forwarding works

```text
orders-api container stdout
        ↓
Kubernetes stores container logs
        ↓  kubectl logs --since=5m (runs on your host)
newline-delimited JSON on stdout
        ↓  pipe into scripts/forward_logs_to_splunk.py
Python reads and validates each JSON line
        ↓  HTTPS POST with Authorization: Splunk <HEC token>
127.0.0.1:8088
        ↓
localhost-only TCP proxy (compose.hec.yaml)
        ↓
Splunk HEC on container port 8088
        ↓
Splunk indexes the event
```

The Kubernetes cluster does not connect directly to Splunk. `kubectl logs`
retrieves a finite batch from Kubernetes to the host running the command. The
Python helper reads each line, parses it as JSON, and wraps it in an HEC
envelope like this:

```json
{
  "event": {
    "level": "INFO",
    "message": "\"GET /healthz HTTP/1.1\" 200 -",
    "client": "10.1.0.27"
  },
  "index": "main",
  "sourcetype": "shop:orders"
}
```

For each line, the helper sends one HTTPS `POST` to
`/services/collector/event`. It sends the token in the HTTP
`Authorization: Splunk <token>` header—not in the event body. Splunk validates
the token and returns a response; the helper stops and reports an error if
delivery fails. At the end it prints the number of accepted events.

The Docker proxy only forwards the TCP connection from host port `8088` to
Splunk's HEC port on the Docker network; it does not parse logs or hold the
token. The helper connects to the proxy using HTTPS. Because the local Splunk
container uses a self-signed certificate, the demo sets
`SPLUNK_HEC_INSECURE_TLS=1`; the helper allows this option only for localhost.
Do not use this certificate bypass for a remote HEC endpoint.

This is a manual batch push, not continuous forwarding. Running the same
`kubectl logs --since=5m` command repeatedly can send duplicate events. The
sample request logs also do not contain a timestamp field recognized by HEC,
so Splunk assigns ingestion time; the Kubernetes log timestamp is not currently
preserved as the event time by this helper.

#### Enable HEC and create a token

In Splunk Web at `http://localhost:8001`:

1. Open **Settings → Data Inputs → HTTP Event Collector**.
2. Select **Global Settings**, enable HEC, set the HEC port to `8088`, and save.
3. Keep SSL enabled. The local Splunk HEC endpoint uses HTTPS with a
   self-signed certificate. The forwarder below has an explicit option to skip
   certificate verification for a localhost URL only; use this only for the
   isolated local demo, not for remote or production Splunk.
4. Select **New Token**, enter a name such as `orders-api-local-demo`, then
   continue.
5. Select `main` as the default index (or choose an existing index and set
   `SPLUNK_INDEX` to match). Use sourcetype `shop:orders` if configurable; the
   forwarder also sends it with each event.
6. Restrict allowed indexes to the selected index if available. Finish and copy
   the token. Treat it as a secret; do not paste it into source files or chat.
   If the token is lost or exposed, disable it and create a replacement.

#### Start the localhost HEC proxy

Splunk Web is published on host port `8001`. HEC uses container port `8088`,
which is not published by the Splunk container. The endpoint is
`https://127.0.0.1:8088/services/collector/event`. Start the proxy:

```bash
docker compose -f compose.hec.yaml up -d
docker compose -f compose.hec.yaml ps
```

The proxy publishes only `127.0.0.1:8088` and forwards to Splunk on the
existing Docker network named `training_training`. Confirm the proxy is
running. If port 8088 is already in use, stop the conflicting local service
or change the host side of the mapping in `compose.hec.yaml` and use the same
port in `SPLUNK_HEC_URL`.

An unauthenticated HTTPS request can be used to confirm the path reaches HEC:

```bash
curl -k -i -X POST \
  https://127.0.0.1:8088/services/collector/event \
  -H 'Content-Type: application/json' \
  --data '{"event":"connectivity_probe"}'
```

An HTTP `401` response with `Token is required` is expected and confirms HEC
responded; it does not ingest the probe event. A connection error means check
the proxy and Splunk container before proceeding.

#### Forward recent application logs

Make sure the app is deployed and has a Kubernetes context:

```bash
kubectl get pods -n training
kubectl logs deployment/orders-api -n training --tail=5
```

Generate a couple of requests through the app's local port-forward if it is
running (`kubectl -n training port-forward service/orders-api 8080:80`):

```bash
curl -sS http://localhost:8080/healthz
curl -sS -X POST http://localhost:8080/orders \
  -H 'Content-Type: application/json' \
  -d '{"customer":"Training","item":"notebook","quantity":1}'
```

In the project directory, enter the HEC token without echoing it and forward a
bounded set of recent logs:

```bash
cd /path/to/Training
printf 'Splunk HEC token: '
read -s -r SPLUNK_HEC_TOKEN
printf '\n'
export SPLUNK_HEC_TOKEN
export SPLUNK_HEC_INSECURE_TLS=1

kubectl logs deployment/orders-api -n training --since=5m \
  | python3 scripts/forward_logs_to_splunk.py

unset SPLUNK_HEC_TOKEN
unset SPLUNK_HEC_INSECURE_TLS
```

The helper validates that each input line is JSON, sends one event at a time,
and reports HEC errors to stderr. A successful response reports how many
events were forwarded. In Bash, enable `set -o pipefail` before the pipeline if
you also want the overall command to fail when `kubectl logs` fails. Avoid
`kubectl logs -f` for the first exercise so the batch is bounded and does not
continuously resend historical events.

On Windows PowerShell, set the token for the current process without saving it
in the repository:

```powershell
$secureToken = Read-Host "Splunk HEC token" -AsSecureString
$env:SPLUNK_HEC_TOKEN = [System.Net.NetworkCredential]::new("", $secureToken).Password
$env:SPLUNK_HEC_INSECURE_TLS = "1"
try {
    kubectl logs deployment/orders-api -n training --since=5m |
        python scripts/forward_logs_to_splunk.py
}
finally {
    Remove-Item Env:SPLUNK_HEC_TOKEN -ErrorAction SilentlyContinue
    Remove-Item Env:SPLUNK_HEC_INSECURE_TLS -ErrorAction SilentlyContinue
}
```

#### Search for the forwarded events

In Splunk Search, select a time range that includes the forwarding run and
search:

```spl
index=main sourcetype=shop:orders
| spath
| sort - _time
| table _time level client message
```

Use the index selected for the HEC token if it is not `main`. If events do not
appear, check the HEC global setting, token's allowed/default index, HEC proxy
status, command output, and selected time range. The forwarding script does
not store the token.

If you are working with approved sample events in Splunk, set the index and
sourcetype in the searches below to the values provided by your administrator.
The starter file [`../splunk/orders.spl`](../splunk/orders.spl) uses
`index=training sourcetype=shop:orders` as example values only.

## 4. SPL search workflow

In Splunk Search, select a time range that includes the events, then run a
specific base search. Narrow the data early with the index, sourcetype, source,
host, or time range.

Use the following placeholders in this guide:

```text
index=<training_index> sourcetype=<orders_sourcetype>
```

Replace both placeholders with the actual values configured in your Splunk
environment. They are explanatory placeholders and are not literal SPL.

### Find recent API events

```spl
index=<training_index> sourcetype=<orders_sourcetype>
| sort - _time
| table _time level client message
```

This searches the selected data and displays the most recent event first.
If `level`, `client`, or `message` are not extracted fields in your environment,
inspect `_raw` and coordinate JSON field extraction with the Splunk
administrator.

### Extract JSON fields at search time

```spl
index=<training_index> sourcetype=<orders_sourcetype>
| spath
| table _time level client message
```

`spath` extracts fields from JSON-formatted events. It may be unnecessary if
the sourcetype already extracts JSON fields. Use the field list or
`| fieldsummary` to check what Splunk has extracted.

### Search for HTTP 4xx responses

Because the status is text inside `message`, search for the relevant request
log text:

```spl
index=<training_index> sourcetype=<orders_sourcetype> " 4"
| spath
| table _time client message
```

The broad text search can also match other values containing `" 4"`. A more
specific search after JSON extraction is:

```spl
index=<training_index> sourcetype=<orders_sourcetype>
| spath
| where match(message, "\" [45][0-9][0-9] ")
| table _time client message
```

This matches a three-digit 4xx or 5xx status within the request message. Check
the actual events in your environment before relying on a regular expression;
formatting may differ if a different server or log format is used.

### Count requests over time

```spl
index=<training_index> sourcetype=<orders_sourcetype>
| timechart span=1m count
```

`timechart` groups event counts into one-minute buckets. Choose a span that
fits the amount of traffic and the time range; a quiet training API may have
many empty buckets.

### Compare HTTP success and error responses

This example derives a temporary status field from the log message:

```spl
index=<training_index> sourcetype=<orders_sourcetype>
| spath
| rex field=message "\" (?<status_code>[1-5][0-9][0-9]) "
| eval response_class=case(
    status_code >= 500, "5xx",
    status_code >= 400, "4xx",
    status_code >= 200, "2xx",
    true(), "other"
  )
| timechart span=5m count by response_class
```

`rex` extracts the numeric status from the sample's message. `eval` derives a
response class. `case` tests conditions in order and returns the first matching
value. Validate extraction on raw events before using this query for alerts.

### Find the busiest request paths

The path is part of `message`, so extract it from the request line:

```spl
index=<training_index> sourcetype=<orders_sourcetype>
| spath
| rex field=message "\"(?<method>[A-Z]+) (?<path>[^ ]+) "
| stats count by method path
| sort - count
| head 10
```

Do not treat arbitrary URLs, client IDs, or user-supplied values as metric-like
dimensions without considering cardinality and privacy. Avoid indexing
sensitive request data.

## 5. Correct the starter SPL

[`../splunk/orders.spl`](../splunk/orders.spl) includes a sample query:

```spl
index=training sourcetype=shop:orders
| spath
| timechart span=5m count by level
```

This is useful for demonstrating event counts by `level`, but note that the
sample application currently logs all request records with `level=INFO`. The
chart will not distinguish HTTP failures. To chart response classes, extract
the HTTP status from `message` and use the `rex`/`eval` query above.

The starter file also includes an example `level=ERROR` search in a comment.
That search is appropriate only if another component emits error-level events
in the same sourcetype. It does not find failed HTTP responses from this
application as currently implemented.

## 6. Build a dashboard

The ready-to-import Simple XML dashboard is
[`../splunk/orders-api-dashboard.xml`](../splunk/orders-api-dashboard.xml). It
contains a time-range picker and panels for request volume, response classes,
4xx count, recent requests, and top methods/paths. Its searches use
`index=main sourcetype=shop:orders`, matching the local demo settings.

To install it in Splunk Web:

1. Open **Dashboards** and choose **Create New Dashboard**.
2. Select a classic/Simple XML dashboard if the UI asks for a dashboard type.
3. Give it a name such as `Orders API Operations` and save it.
4. Open the dashboard and choose **Edit → Source** (the exact menu label can
   vary between Splunk versions).
5. Replace the editor contents with the full contents of
   [`../splunk/orders-api-dashboard.xml`](../splunk/orders-api-dashboard.xml)
   and save.
6. Set the time picker to a range that includes the forwarded events, such as
   **Last 15 minutes**.

If your HEC token writes to an index other than `main`, edit the dashboard
source and replace `index=main` in each panel search with your index. Keep
`sourcetype=shop:orders` consistent with the HEC token/event configuration.

The dashboard panels are:

1. **Requests per minute** — request count over time.
2. **HTTP response classes** — 2xx, 4xx, and 5xx counts extracted from the
   HTTP status embedded in `message`.
3. **4xx responses** — a single count for the selected time range.
4. **Recent API requests** — latest 20 records.
5. **Top request methods and paths** — the most common routes.

For a dashboard built manually, add panels based on searches such as:

1. **Request volume** — `timechart span=1m count`
2. **Response class over time** — the `rex`/`eval`/`timechart` search above
3. **Recent 4xx/5xx events** — a table with `_time`, `client`, and `message`
4. **Top paths** — the `stats count by method path` search

For each panel:

- Set a useful title and description.
- Choose a time range appropriate to the training traffic.
- Confirm the search returns data before saving it.
- Include units and labels that explain what is being counted.
- Avoid exposing personal or sensitive values.
- Avoid a panel that implies a rate or percentage when it only displays raw
  event counts.

Dashboard menus and creation flows differ between Splunk Enterprise and
Splunk Cloud versions. Follow your environment's UI and access procedures.

## 7. Create and test an alert

Start with a search validated against known events. The sample app's standard
request logger records HTTP status in `message`, but every request record has
`level=INFO`. It generates 4xx events for invalid requests and unknown routes;
it does not intentionally generate 5xx events. Therefore, use a 4xx alert for
the hands-on test and treat a 5xx alert as a production-style example.

### Testable alert: any 4xx response

Use this search for a short training window:

```spl
index=main sourcetype=shop:orders
| spath
| rex field=message "\" (?<status_code>[1-5][0-9][0-9]) "
| eval status_code=tonumber(status_code)
| where status_code >= 400 AND status_code < 500
| stats count as client_errors
```

In another terminal, generate a 404 event through the API. For the Kubernetes
deployment with port-forward active:

```bash
curl -i http://localhost:8080/not-a-route
```

For the Docker Compose app, use the same URL while `orders-api` is running.
Forward Kubernetes logs if using the Kubernetes deployment, then rerun the
search with the time range set to include the event. The search should return
a positive `client_errors` count.

### Sample alert: Orders API - 4xx observed

The project includes a scheduled alert definition in
[`../splunk/savedsearches.conf`](../splunk/savedsearches.conf). The Splunk
Compose service mounts it into the Search app, so the alert is provisioned
when the Splunk container starts. It runs once per minute over the previous
five minutes, triggers when at least one 4xx event is found, and suppresses
repeat triggers for five minutes. It has no email, webhook, or incident
notification action.

To test it:

1. Sign in to Splunk Web and open **Search & Reporting → Alerts**. Find
   **Orders API - 4xx observed** and confirm that it is enabled.
2. Generate an unknown-route request:

   ```bash
   curl -i http://localhost:8080/not-a-route
   ```

3. Ensure that event is ingested in `main` with sourcetype `shop:orders`.
   Compose app logs can be sent directly to HEC when configured with a token.
   Kubernetes logs need to be forwarded using the bounded batch procedure in
   this guide.
4. Wait for the next scheduled run, then inspect the alert's triggered-alert
   history. You can also run the alert search manually to confirm it returns
   a positive `client_errors` count.
5. To disable the training alert, turn it off in Splunk Web or remove its
   stanza from `splunk/savedsearches.conf` and recreate the Splunk service so
   the mounted configuration is applied.

Splunk Enterprise and Splunk Cloud versions can label scheduling and trigger
options differently. Use the equivalent option in the installed version.
Scheduled alerts are evaluated against their configured time range and
frequency. This sample's five-minute suppression limits repeated triggers
while its search window overlaps. For a real alert, tune the schedule,
threshold, suppression/throttling, and response runbook to expected traffic.

### Production-style example: 5xx responses

The sample API does not provide a normal request that returns 5xx. This query
illustrates how to count server-side responses if the service emits them:

```spl
index=<training_index> sourcetype=<orders_sourcetype>
| spath
| rex field=message "\" (?<status_code>[1-5][0-9][0-9]) "
| eval status_code=tonumber(status_code)
| where status_code >= 500
| stats count as server_errors
```

Use **Save As → Alert** to save this only in an environment where the event
format has been validated. Set an owner, an appropriate threshold, a
suppression/throttling period, and a response runbook before configuring any
notification action.

The correct threshold depends on normal traffic. Alerting on one event may be
useful for this exercise but noisy in a real service. Consider both error count
and request volume, and document the expected response.

Do not create notifications to real incident channels as part of this lab
without approval.

## 8. Troubleshoot missing or unexpected results

If a search returns no events:

1. Expand the time range.
2. Confirm the selected index and sourcetype with the Splunk administrator.
3. Confirm log collection is configured for the cluster/namespace.
4. Generate a harmless request and check its source log:

   ```bash
   kubectl logs deployment/orders-api -n training --tail=20
   ```

5. Search broadly within the approved training index, then add filters one at a
   time.
6. Check whether JSON fields are extracted at all; use `_raw` and `spath`.
7. Check that the selected sourcetype matches the actual log format.

If events appear but fields are missing:

- Inspect the raw event.
- Run `| spath` to test search-time JSON extraction.
- Confirm whether the event is one JSON object per line.
- Ask the Splunk administrator to review sourcetype and field-extraction
  settings.

If a chart shows zero errors:

- Confirm the application generated an HTTP failure event.
- Inspect the event's `message` field; status is embedded in the string.
- Do not filter by `level=ERROR` for this app's HTTP responses.
- Test the `rex` extraction against one known event before charting or alerting.

If alert volume is unexpectedly high:

- Check the time window, schedule, and event count.
- Confirm retries or repeated requests are not inflating counts.
- Review throttling/suppression and the alert's action configuration.
- Compare against normal request volume and known deployments.

## 9. Generate safe sample events

If the Kubernetes service is available locally through port-forwarding, use
harmless test requests to create 2xx, 4xx, and 5xx examples only where the app
actually emits them:

```bash
curl -i http://localhost:8080/healthz
curl -i -X POST http://localhost:8080/orders \
  -H 'Content-Type: application/json' \
  -d '{"customer":"Training","item":"notebook","quantity":1}'
curl -i -X POST http://localhost:8080/orders \
  -H 'Content-Type: application/json' \
  -d '{"customer":"Training","item":"notebook","quantity":0}'
curl -i http://localhost:8080/not-a-route
```

The first request should be 200, the valid order 201, and the invalid order
and unknown route 400 and 404 respectively. The sample app does not intentionally
generate a 5xx response through these requests. Confirm the results in the
application logs before expecting them in Splunk; forwarding may be delayed or
unavailable.

## 10. Completion checklist

- I know the approved index, sourcetype, and ingestion path for the lab.
- I can explain the sample JSON fields and the limitation that HTTP status is
  embedded in `message`.
- I can use `spath`, `rex`, `stats`, and `timechart` to answer operational
  questions.
- I can validate a query against raw events before using it in a dashboard or
  alert.
- I can explain time range, threshold, alert ownership, and false-positive
  risk.
- I know not to send secrets or unapproved production data to Splunk.

## Next topic

After Splunk, the next topic in the curriculum is **Production Debugging and
Incident Management**: impact assessment, evidence collection, mitigation,
recovery verification, and root-cause analysis.
