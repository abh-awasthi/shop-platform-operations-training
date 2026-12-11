# Python for Operations: Read, Test, and Debug the Order API

This guide uses the repository's dependency-free order API to practice reading
existing Python, understanding HTTP request handling, running tests, and
debugging failures. It focuses on operationally useful Python rather than
teaching every language feature.

> **Training only:** the API stores orders in process memory, has no
> authentication, and is not production-ready. The server binds to
> `0.0.0.0`, so it listens on all host interfaces; run it only on a trusted,
> isolated training machine/network. Do not send real customer data, secrets,
> or credentials.

## Learning goals

By the end, you should be able to:

- Trace an HTTP request through Python code to its response.
- Explain variables, functions, imports, exceptions, dictionaries, lists, and
  basic type checks used by the app.
- Run the unit tests and interpret a failure.
- Use logs and `pdb` to find the point where behavior diverges from expectation.
- Make a small, test-backed change without weakening validation or exposing
  sensitive data.

## 1. Check the environment

The project targets Python 3.10 or later and uses only the Python standard
library for the app and tests:

```bash
cd /path/to/Training
python3 --version
make --version
```

On Windows, run the Python commands from PowerShell; if `make` is unavailable,
use the equivalent `python -m unittest` command below. This app does not need
an AWS CLI, Pulumi, or a Python package install to run.

## 2. Read the program from the outside in

Start with [`../app/main.py`](../app/main.py). Read it in this order:

1. **Imports and constants:** standard-library modules support JSON, HTTP,
   environment variables, TLS, queues, and threads. `MAX_BODY_BYTES` sets a
   request-body limit; `HEC_QUEUE_SIZE` caps the optional Splunk forwarding
   queue.
2. **State:** `orders`, `orders_created`, and `http_errors` are process-local
   values. `state_lock` protects shared state as HTTP requests are handled by
   multiple threads.
3. **Optional Splunk forwarder:** `create_hec_forwarder()` reads environment
   variables. It returns no forwarder if `SPLUNK_HEC_TOKEN` is absent. Do not
   set a real token in shell history or commit it to files.
4. **HTTP handler:** `OrderHandler` implements GET/POST behavior and JSON
   responses.
5. **Startup:** `main()` validates `PORT`, binds the HTTP server, logs startup,
   and serves requests until interrupted.

As you read, answer:

- Which functions have side effects?
- Which values are global, and which belong to one request?
- What can fail because of invalid input, environment configuration, or an
  external Splunk endpoint?
- Which errors become HTTP responses, and which stop program startup?

### Python concepts used here

- `import` loads modules and symbols.
- A `def` statement defines a function or method.
- `dict` maps keys to values; JSON objects become Python dictionaries.
- `list` holds an ordered sequence; this app uses one for orders.
- `None` represents an absent value, such as a disabled HEC forwarder.
- `try` / `except` handles expected failures such as invalid JSON or a bad
  environment value.
- `with` manages a context and is used here with locks and network responses.
- Type annotations document expected values; they do not automatically
  validate all runtime inputs.
- `isinstance(True, int)` is true in Python, so the order validation explicitly
  rejects Boolean `quantity` values before accepting integers.

## 3. Start the API and make requests

Run the API from the repository root, on a trusted, isolated machine/network.
The source binds to `0.0.0.0`; using `127.0.0.1` in the client URL does not
change the server's listening address:

```bash
python3 app/main.py
```

In another terminal, try its health endpoints:

```bash
curl -i http://127.0.0.1:8080/healthz
curl -i http://127.0.0.1:8080/readyz
```

Create and list an order:

```bash
curl -i -X POST http://127.0.0.1:8080/orders \
  -H 'Content-Type: application/json' \
  -d '{"customer":"Ada","item":"book","quantity":2}'

curl -sS http://127.0.0.1:8080/orders
curl -sS http://127.0.0.1:8080/metrics
```

Expected behavior:

- `GET /healthz` returns `200` with `{"status":"ok"}`.
- `GET /readyz` returns `200` by default.
- A valid `POST /orders` returns `201` and an order with an incrementing `id`.
- `GET /orders` returns orders held in this process.
- `GET /metrics` exposes `orders_created_total` and `http_errors_total`.

Press Ctrl+C in the server terminal to stop it. Restarting the process clears
all orders and counters.

## 4. Trace a POST request

For `POST /orders`, follow the code path in `OrderHandler.do_POST()`:

1. Parse the URL path and reject anything except `/orders`.
2. Parse `Content-Length` and require a body between 1 and 65,536 bytes.
3. Decode the body as JSON; reject invalid JSON or non-object JSON values.
4. Read `customer`, `item`, and `quantity`.
5. Require non-empty strings for customer and item, and a positive integer
   quantity. Explicitly reject Boolean quantities.
6. Acquire `state_lock`, create an ID and append the order, then increment the
   created counter.
7. Return HTTP `201` with the created order.

The order and counter update happen under the same lock so concurrent request
threads do not interleave that update. The GET handler also uses the lock to
copy the order list or read counters.

Try invalid requests and predict the result before running them:

```bash
# Missing body: HTTP 400
curl -i -X POST http://127.0.0.1:8080/orders

# JSON array instead of an object: HTTP 400
curl -i -X POST http://127.0.0.1:8080/orders \
  -H 'Content-Type: application/json' \
  -d '[]'

# Boolean is not accepted as an integer quantity: HTTP 400
curl -i -X POST http://127.0.0.1:8080/orders \
  -H 'Content-Type: application/json' \
  -d '{"customer":"Ada","item":"book","quantity":true}'

# Unknown route: HTTP 404
curl -i http://127.0.0.1:8080/missing
```

Afterward, inspect `/metrics`. Error responses increment `http_errors_total`;
rejected orders do not increment `orders_created_total`.

## 5. Environment-driven behavior

`PORT` selects the listening port. The app rejects a non-integer or a value
outside 1-65535:

```bash
PORT=8081 python3 app/main.py
curl -i http://127.0.0.1:8081/healthz
```

`APP_READY=false` makes `/readyz` return `503`, without making `/healthz`
unhealthy:

```bash
APP_READY=false PORT=8081 python3 app/main.py
```

Environment variables configure behavior without editing source. Avoid
printing the complete process environment in logs or support requests; it may
contain credentials.

Optional Splunk HEC forwarding is enabled only when `SPLUNK_HEC_TOKEN` is set.
Other settings include `SPLUNK_HEC_URL`, `SPLUNK_INDEX`,
`SPLUNK_SOURCETYPE`, and `SPLUNK_HEC_INSECURE_TLS`. Insecure TLS is deliberately
restricted to local endpoint names in this app. Follow the
[Splunk guide](splunk-guide.md) for a safe local lab; never put the token in
source, commits, screenshots, or chat.

## 6. Run and understand the tests

Run the full focused test suite:

```bash
make test
```

Equivalent standard-library command:

```bash
python3 -m unittest discover -s tests -v
```

Tests live in [`../tests/test_app.py`](../tests/test_app.py). They start a real
HTTP server on an ephemeral localhost port, issue HTTP requests, and check
status codes and response bodies. `setUp()` clears shared state before each
test. The Splunk tests use mocks so they do not need a real Splunk server.

To run one test method:

```bash
python3 -m unittest tests.test_app.OrderApiTests.test_create_and_list_order -v
```

If that module path is not importable in your checkout, use discovery with a
test name pattern:

```bash
python3 -m unittest discover -s tests -p 'test_app.py' -v
```

### Exercise: add a validation case

In a scratch branch, add a test proving a whitespace-only customer is rejected
with HTTP `400`:

1. Add the test to `OrderApiTests`.
2. Run only the new test and confirm it fails for the intended reason.
3. Update validation only if needed.
4. Run the new test, then the full suite.
5. Review the diff and confirm valid order behavior remains covered.

Do not delete or weaken existing tests just to make a change pass.

## 7. Debug a failing request

Use the observable response and server log first:

1. Reproduce one failure with `curl -i`.
2. Record method, path, status, safe request shape, and timestamp. Never record
   credentials or real customer data.
3. Inspect the server log for the matching request.
4. Read the handler's branches in order and identify the first branch that
   should have handled the input.
5. Add or adjust a test that captures the bug.
6. Make the smallest fix, rerun the test, then run all tests.

For a local, non-sensitive reproduction, use Python's built-in debugger:

```bash
python3 -m pdb app/main.py
```

At the debugger prompt, use:

- `b app/main.py:LINE` to set a breakpoint at a source line.
- `c` to continue.
- Send a single test request from another terminal.
- `n` to execute the next line, `s` to step into a call, and `p variable` to
  inspect a value.
- `where` to inspect the stack and `q` to quit.

Replace `LINE` with a current line number in `do_POST()`. Do not print or share
environment values that may contain tokens.

When tests fail, inspect the first assertion failure and its traceback. The
final summary may include cascading failures; begin at the earliest specific
failure rather than debugging the last line of output.

## 8. Error handling and logging

The API handles expected bad client input with explicit `400` or `404` responses.
It also validates `PORT` at startup and raises a clear `SystemExit` message for
invalid configuration. The optional HEC code translates HTTP, URL, JSON, and
OS errors into operational messages.

Good operational debugging distinguishes:

- **Client error:** malformed request, missing field, invalid type or route.
- **Configuration error:** invalid `PORT` or HEC TLS setting.
- **Dependency error:** Splunk HEC unavailable or rejecting an event.
- **Application defect:** unexpected exception or incorrect state transition.
- **Capacity/limits:** body exceeds the configured maximum or bounded HEC
  forwarding queue is full.

Logs are JSON lines written to stdout; HEC delivery failures are logged to
stderr. Do not log request authorization headers or secrets. A full HEC queue
is reported as an error instead of silently growing without bound.

## 9. Important limitations to explain

- **In-memory storage:** data and counters disappear on restart; there is no
  database or persistence.
- **No authentication:** anyone who can reach the listener can use the routes.
- **Development server:** Python's `http.server` is for teaching, not a
  production application server.
- **No durable queue integration:** the app does not publish to the Pulumi SQS
  queue. The SQS exercise sends messages separately with AWS CLI.
- **No AWS workload identity:** the API does not access S3 or CloudWatch.
- **Concurrency:** the server uses request threads and a lock for shared
  in-process state, but that does not make the state durable or shared between
  multiple processes.

These are deliberate scope choices for training. Do not expose the app publicly
or use it to process real orders.

## 10. Completion exercise

- [ ] Explain the path from `do_POST()` to the `201` response.
- [ ] Predict and verify responses for malformed JSON, wrong JSON shape,
  invalid fields, and an unknown route.
- [ ] Run one test by name and the full test suite.
- [ ] Add a test-first validation change in a scratch branch.
- [ ] Use a breakpoint or logs to inspect one local failure.
- [ ] Explain why restarting the process loses orders.
- [ ] State which production components would be needed for durable storage,
  authentication, deployment, and monitoring.

Continue with **Authentication and Authorization** after completing this guide.
