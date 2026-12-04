# Bash Scripting for Operations

This guide covers Bash fundamentals for operating and troubleshooting the
training application. It uses the project scripts
[`../scripts/healthcheck.sh`](../scripts/healthcheck.sh) and
[`../scripts/triage.sh`](../scripts/triage.sh).

## 1. Run the existing scripts

From the project directory:

```bash
cd /path/to/Training
bash -n scripts/healthcheck.sh scripts/triage.sh
```

`bash -n` checks shell syntax without running the script.

Start the app using Kubernetes port-forwarding if it is not already active:

```bash
kubectl -n training port-forward service/orders-api 8080:80
```

In another terminal:

```bash
bash scripts/healthcheck.sh
bash scripts/healthcheck.sh http://127.0.0.1:8080
```

The script checks `/healthz` and `/readyz`. It exits non-zero if a request
fails. The port-forward must remain active in the other terminal.

The Kubernetes triage helper gathers common first-response evidence:

```bash
bash scripts/triage.sh
bash scripts/triage.sh training orders-api
```

It needs `kubectl` and a working cluster context. Review the commands before
running them against any context other than the disposable training cluster.

## 2. Anatomy of an operations script

Example from `scripts/healthcheck.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail

base_url="${1:-http://127.0.0.1:8080}"
for endpoint in healthz readyz; do
  printf '%s: ' "$endpoint"
  curl --fail --silent --show-error --max-time 3 "${base_url}/${endpoint}"
  printf '\n'
done
```

### Shebang

```bash
#!/usr/bin/env bash
```

The shebang asks the operating system to find Bash through `env`. This avoids
assuming that Bash is installed at exactly `/bin/bash`.

### Strict mode

```bash
set -euo pipefail
```

| Option | Effect |
|---|---|
| `-e` | Exit when a command fails in many common contexts. There are exceptions, such as commands used in conditionals and parts of `&&`/`||` lists. |
| `-u` | Treat expansion of an unset variable as an error. |
| `-o pipefail` | Return a failed status if any command in a pipeline fails, rather than only reporting the last command's status. |

Strict mode helps surface errors but does not replace explicit error handling.
For example, `set -e` behavior inside functions, subshells, and conditionals can
be surprising; use `if command; then ... else ... fi` when the failure is
expected and must be handled.

### Positional parameters and defaults

```bash
base_url="${1:-http://127.0.0.1:8080}"
```

`$1` is the first argument. `${1:-default}` uses the default if the argument is
unset or empty.

In `triage.sh`:

```bash
namespace="${1:-training}"
deployment="${2:-orders-api}"
```

The first and second arguments override the namespace and Deployment name.
Quote variable expansions when passing values as arguments:

```bash
kubectl -n "$namespace" describe deployment "$deployment"
```

Quotes preserve spaces as part of one argument and prevent wildcard expansion.

### Loops

```bash
for endpoint in healthz readyz; do
  ...
done
```

The loop runs its body once for each listed endpoint.

### Exit status

Commands normally return status `0` for success and non-zero for failure.
`curl --fail` makes HTTP 4xx/5xx responses fail instead of treating them as
successful transfers. `--max-time 3` bounds the request duration.

The helper checks whether `kubectl` is available before using it:

```bash
command -v kubectl >/dev/null 2>&1 || {
  printf 'kubectl is required for this triage helper\n' >&2
  exit 127
}
```

`>&2` sends the message to standard error. Exit code `127` conventionally
indicates that a required command was not found.

## 3. Common shell tools

Use the smallest command that answers the question, and keep the original
evidence available when investigating incidents.

### `grep`: find matching lines

```bash
kubectl get events -n training --sort-by=.lastTimestamp \
  | grep -iE 'warning|failed|back-off'
```

- `-i` ignores case.
- `-E` enables extended regular expressions.

With `set -o pipefail`, a no-match exit status from `grep` can make the complete
pipeline return non-zero. That is useful when no match is meaningful, but handle
it explicitly if no matches are an expected result.

### `awk`: select fields

```bash
kubectl get pods -n training \
  | awk 'NR == 1 || $3 != "Running" || $2 !~ /^[0-9]+\/[0-9]+$/'
```

`NR` is the input record number and `$1`, `$2`, etc. are whitespace-separated
fields. This example always prints the header and prints rows whose status is
not `Running` or whose readiness field is not a fraction.

Kubernetes output formats can change; prefer structured output such as JSONPath
or `-o json` for automation that must be reliable.

### `sed`: transform text

```bash
printf '%s\n' 'orders-api.training.svc.cluster.local' \
  | sed 's/\.training\./.test./'
```

This substitutes the first matching `.training.` with `.test.`. The example
prints transformed text; it does not edit a file.

### `curl`: call an HTTP endpoint

```bash
curl --fail --silent --show-error --max-time 3 \
  http://127.0.0.1:8080/healthz
```

For diagnosis, add `-i` to display response headers or `-v` to inspect connection
details. Avoid putting credentials directly in shell history or command-line
arguments.

### `jq`: parse JSON

If `jq` is installed, parse an API response:

```bash
curl --fail --silent http://127.0.0.1:8080/orders \
  | jq '.orders[] | {id, customer, item, quantity}'
```

Parse JSON application logs captured from Kubernetes:

```bash
kubectl logs deployment/orders-api -n training --tail=50 \
  | jq -r '[.level, .message, .client] | @tsv'
```

These commands depend on the response/log lines being valid JSON. If one line is
not valid JSON, `jq` reports an error; do not silently discard malformed
records during incident analysis.

## 4. Pipelines and preserving failures

A common trap is piping a command into a formatter and only seeing the
formatter's exit status:

```bash
some_command | grep pattern
```

Without `pipefail`, the pipeline's status is normally the status of `grep`.
Even with `pipefail`, a no-match from `grep` can be a failure. Know what each
status means before using it in automation.

Safer approaches include:

```bash
if some_command | grep -q pattern; then
  printf 'match found\n'
else
  printf 'no match or command failed\n' >&2
fi
```

For commands where distinguishing upstream failure from no match matters, save
the output to a temporary file with a controlled, unique path or handle the
producer and consumer statuses separately. Avoid hiding errors with
`2>/dev/null` unless the error is intentionally irrelevant.

Do not use `|| true` as a general fix for a failing command; it can turn a real
failure into an apparent success.

## 5. Bounded retry exercise

Retries can help with transient startup delays, but must be bounded and must
report failure. Run this in the terminal while the Kubernetes port-forward is
active:

```bash
url='http://127.0.0.1:8080/readyz'
attempt=1
max_attempts=5

until curl --fail --silent --show-error --max-time 2 "$url"; do
  if [ "$attempt" -ge "$max_attempts" ]; then
    printf 'Health check failed after %s attempts: %s\n' "$attempt" "$url" >&2
    exit 1
  fi

  printf 'Attempt %s failed; retrying in 2 seconds\n' "$attempt" >&2
  attempt=$((attempt + 1))
  sleep 2
done

printf '\nHealth check succeeded\n'
```

Stop the port-forward and run it again to observe the bounded failure. The
script should stop after five attempts and return non-zero; restart the
port-forward and verify it succeeds.

Retries are not a substitute for diagnosing the cause. Choose limits and
intervals appropriate to the operation, and avoid retrying non-idempotent
actions such as creating a payment or order without an idempotency strategy.

## 6. Safe scripting practices

- Quote variable expansions: `"$name"`, `"${array[@]}"`.
- Use arrays for command arguments instead of building a command string.
- Validate inputs before using them in commands.
- Set timeouts for network calls and retries.
- Send diagnostics to stderr and preserve meaningful exit codes.
- Avoid printing secrets; disable shell tracing (`set -x`) around sensitive data.
- Review destructive commands before running them; avoid broad paths and
  unbounded loops.
- Prefer structured output (`-o json` plus `jq`) over parsing human-formatted
  tables in long-lived automation.
- Test syntax with `bash -n` and behavior with safe local inputs.

## 7. macOS notes

The default macOS Bash may be an older 3.x release. Check with:

```bash
bash --version
```

The project scripts use basic Bash features compatible with older Bash versions.
Do not assume newer features such as associative arrays or `mapfile` are
available in the system Bash. If a team standardizes on a newer Bash, document
and install that version consistently.

## Completion checklist

- I can explain the shebang, strict-mode options, parameters, quoting, and exit
  status in both project scripts.
- I can run the health check and explain how a failed request affects its exit
  code.
- I can use `grep`, `awk`, and `sed` for bounded inspection without mistaking
  formatted output for a stable API.
- I can use `curl` with a timeout and `jq` to inspect JSON.
- I can explain how a pipeline can hide an upstream failure.
- I can write a bounded retry that reports failure rather than retrying forever.

## Next topic

After Bash scripting, the next topic in the curriculum is **Splunk**: SPL
queries, log analysis, dashboards, alerts, and production troubleshooting.
