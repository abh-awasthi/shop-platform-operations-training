# Apache Flink: Run a Job, Checkpoint State, and Recover

This guide starts a small, disposable Flink session cluster with Docker
Compose, submits a streaming example, and walks through the JobManager,
TaskManager, checkpoints, savepoints, failure recovery, and troubleshooting.
It is a local learning lab; no cloud account, Kafka cluster, or production
data is needed.

> **Training environment only:** this is a single JobManager and one
> TaskManager on one machine. It demonstrates Flink concepts, not production
> high availability. Use only synthetic/example data. The Web UI is available
> on host loopback only.

## What Flink does

Apache Flink is a distributed processing engine for stateful stream processing
and batch workloads. A Flink job is a graph of operators (for example source,
map, keyBy, window, and sink) that runs across worker processes.

- **JobManager:** accepts jobs, coordinates scheduling, checkpoints, and
  recovery, and serves the Web UI / REST API.
- **TaskManager:** executes job subtasks in task slots and reports resources and
  task status to the JobManager.
- **Operator state:** state maintained by an operator, such as a window's
  aggregates or a keyed counter.
- **Checkpoint:** a consistent recovery snapshot coordinated with source
  positions. Flink uses it to recover a running job after a failure.
- **Savepoint:** a user-triggered, portable snapshot used for planned stop,
  restore, or compatible job updates.
- **Backpressure:** downstream processing cannot keep up, causing pressure to
  propagate upstream and reduce source throughput.

```text
Job client -> JobManager :8081
                 |
                 +---- schedules job subtasks ----> TaskManager task slots
                 |
                 +---- coordinates checkpoints -> shared checkpoint storage
```

In this local setup, checkpoints and savepoints use a shared Docker named
volume. That is suitable for the single-machine lab, not for a distributed
production cluster.

## 1. Prerequisites

- Docker Desktop or a local Docker Engine with Docker Compose v2.
- Enough memory allocated to Docker Desktop for a small Java-based cluster.
- A terminal in the repository root.

Check Docker:

```bash
docker info
docker compose version
```

This lab has a separate Compose file so it does not start the orders API,
Prometheus, or Grafana:

- [`flink/compose.yaml`](flink/compose.yaml): isolated JobManager/TaskManager
  cluster, checkpoint settings, and local state volume.
- [`flink/Dockerfile`](flink/Dockerfile): pinned Flink image and writable
  ownership for the named state volume, while the Flink services run as the
  non-root `flink` user.

The Compose file pins the official Docker Hub Flink image to
`flink:2.1.1-scala_2.12`. The Apache Docker guide recommends explicit Flink and
Scala version tags instead of `latest`. See the
[official Flink Docker setup guide](https://nightlies.apache.org/flink/flink-docs-release-2.1/docs/deployment/resource-providers/standalone/docker/).

## 2. Start the session cluster

From the repository root:

```bash
docker compose -f training/flink/compose.yaml up --build -d
docker compose -f training/flink/compose.yaml ps
```

The first run downloads the Flink image and builds a thin local image for
volume permissions. Wait until both services are running. Open the Web UI at
[http://localhost:8082](http://localhost:8082).

The upstream Flink REST/Web UI port inside the container is `8081`; this lab
publishes it as host port `8082` to avoid conflict with the Java demo in the
main Compose stack.

Inspect service logs:

```bash
docker compose -f training/flink/compose.yaml logs --tail=100 jobmanager taskmanager
```

Check cluster overview in the Web UI. It should show a running JobManager and
at least one TaskManager with available task slots.

## 3. Submit the streaming example

The official Flink Docker image includes example job JARs. Submit the
streaming `TopSpeedWindowing` example to the session cluster:

```bash
docker compose -f training/flink/compose.yaml exec jobmanager \
  ./bin/flink run -d ./examples/streaming/TopSpeedWindowing.jar
```

The Flink CLI runs inside the JobManager container. The `-d` flag submits the
job detached; the session cluster remains available for more jobs. The example
uses synthetic input and a windowed computation, and does not read from the
orders API.

List jobs through the REST API:

```bash
curl -sS http://localhost:8082/jobs
```

In the UI, select the running job and explore its job graph, vertices,
parallelism, task states, and accumulators. The job graph is the runtime view
of the operators and their dataflow connections.

Get the job ID in a shell variable:

```bash
JOB_ID=$(curl -sS http://localhost:8082/jobs |
  python3 -c 'import json,sys; print(next(j["id"] for j in json.load(sys.stdin)["jobs"] if j["status"] == "RUNNING"))')
printf 'Job ID: %s\n' "$JOB_ID"
```

If this command finds no running job, inspect the Web UI and JobManager /
TaskManager logs before submitting another copy.

## 4. Understand task slots and parallelism

A TaskManager provides a configured number of task slots. A slot is a resource
allocation unit for parallel job tasks; it is not the same thing as a CPU
core, container, or job. The sample cluster configures two slots on its one
TaskManager.

In the Web UI, inspect the job's parallelism and the TaskManager's available
slots. Ask:

- How many subtasks are scheduled for each operator?
- Are there enough slots for the job's configured parallelism?
- Is a subtask busy, idle, backpressured, or waiting for resources?

For production, slot count, CPU, managed memory, network memory, parallelism,
and isolation must be sized together. Do not treat adding slots as a guaranteed
performance fix.

## 5. Observe checkpoints

The lab configures periodic checkpoints every 10 seconds, with a five-second
minimum pause and 60-second timeout. Checkpoint files are written to the
shared Docker volume at the configured Flink path.

In the Web UI:

1. Select the running job.
2. Open **Checkpoints**.
3. Wait for one or more checkpoints to complete.
4. Inspect the latest checkpoint's duration, state size, and acknowledged /
   pending task counts.

Checkpointing snapshots managed Flink state and source positions consistently
so the job can recover after a failure. A configured interval does not
guarantee success: checkpoints can fail because of unavailable storage,
timeouts, backpressure, insufficient resources, or operator failures. Inspect
the checkpoint failure reason and task logs.

This lab keeps externalized checkpoints on cancellation to support the
learning exercise. That makes cleanup your responsibility; the named volume
also contains savepoints.

## 6. Simulate a TaskManager interruption

This exercise stops only the lab TaskManager. Leave the JobManager running:

```bash
docker compose -f training/flink/compose.yaml stop taskmanager
```

Observe the job and checkpoint state in the Web UI, then inspect the
JobManager log:

```bash
docker compose -f training/flink/compose.yaml logs --tail=100 jobmanager
```

The job may fail over and retry according to the configured restart strategy.
With no TaskManager available, the job cannot make progress. Restore the worker
promptly:

```bash
docker compose -f training/flink/compose.yaml start taskmanager
```

Wait for the TaskManager to register and inspect the job status. If it returns
to **RUNNING**, note the latest completed checkpoint and the recovery
observations. If it becomes **FAILED**, inspect the first exception in the
JobManager / TaskManager logs and checkpoint history before taking another
action. Do not assume a restart succeeded simply because the container is
running.

Record:

- The time the TaskManager stopped and restarted.
- The job status transitions and restart count.
- Whether a completed checkpoint existed before the interruption.
- Any checkpoint / restart failure message.
- Whether the job returned to RUNNING after resources came back.

## 7. Create and restore a savepoint

A savepoint is useful before a planned stop or compatible program update. The
Flink documentation distinguishes savepoints from automatic checkpoints:
checkpoints primarily support automatic fault recovery; savepoints are
user-managed operational snapshots.

Trigger a savepoint for the running job:

```bash
docker compose -f training/flink/compose.yaml exec jobmanager \
  ./bin/flink savepoint "$JOB_ID" file:///opt/flink/state/savepoints
```

Wait for the command to report completion and record the full savepoint path
it prints. It should be under `/opt/flink/state/savepoints` in the container.
The directory is backed by the named volume and shared with the TaskManager.

For a planned stop, use Flink's stop-with-savepoint command:

```bash
docker compose -f training/flink/compose.yaml exec jobmanager \
  ./bin/flink stop --savepointPath file:///opt/flink/state/savepoints "$JOB_ID"
```

Wait until the job is no longer running, then resubmit the same job from the
savepoint. Replace the sample path with the exact path reported by the
savepoint operation:

```bash
docker compose -f training/flink/compose.yaml exec jobmanager \
  ./bin/flink run -d \
  -s file:///opt/flink/state/savepoints/savepoint-<job-id>-<savepoint-id> \
  ./examples/streaming/TopSpeedWindowing.jar
```

The shell angle-bracket text above is a placeholder, not a literal path. If
Flink reports that state cannot be mapped, stop and investigate the job
graph, operator identities, and compatibility before considering
`--allowNonRestoredState`. Skipping unmatched state can lose correctness; it
is not a generic way to bypass restore errors.

Flink's
[checkpoint documentation](https://nightlies.apache.org/flink/flink-docs-release-2.1/docs/ops/state/checkpoints/)
and [savepoint documentation](https://nightlies.apache.org/flink/flink-docs-release-2.1/docs/ops/state/savepoints/)
explain their storage and compatibility behavior in more depth.

## 8. Investigate backpressure and job failures

In the running job's Web UI, open the **Backpressure** view when available.
Observe busy, idle, and backpressured time across subtasks. A backpressured
downstream operator can constrain upstream throughput. Correlate that view
with:

- The operator graph and subtask parallelism.
- Checkpoint duration and alignment / timeout symptoms.
- TaskManager CPU, memory, network, and logs.
- Source and sink throughput / lag, where those connectors exist.

For this example, there is no external Kafka source, database sink, or
orders-API dependency. Do not diagnose missing external systems that the job
does not use. In real jobs, inspect the first meaningful exception and the
operator that failed, then verify resource pressure and dependency health
before changing parallelism or memory.

## 9. Troubleshooting

| Symptom | Checks |
|---|---|
| Web UI does not load | `docker compose ... ps`, port 8082 conflict, JobManager logs |
| No TaskManager in UI | TaskManager logs, `jobmanager.rpc.address`, shared Compose network |
| Job stays in `CREATED` / `SCHEDULED` | TaskManager registration, available slots, job graph and scheduling errors |
| Job fails after submission | Job exceptions in UI, first application / operator stack frame, both service logs |
| No completed checkpoints | Checkpoint settings, shared volume, storage permissions, timeout / failure reason |
| Savepoint cannot be written | Confirm target path, volume mount, free disk space, and service logs |
| Job does not recover after worker returns | Restart attempts, latest completed checkpoint, TaskManager registration, first failure cause |
| Restore rejects a savepoint | Use the matching job artifact and inspect state mapping / operator IDs; do not skip state casually |

Useful commands:

```bash
docker compose -f training/flink/compose.yaml ps
docker compose -f training/flink/compose.yaml logs --tail=200 jobmanager taskmanager
curl -sS http://localhost:8082/overview
curl -sS http://localhost:8082/jobs
```

The Web UI is backed by Flink's REST API. See the
[REST API documentation](https://nightlies.apache.org/flink/flink-docs-release-2.1/docs/ops/rest_api/).

## 10. Stop the cluster and clean up

Stop and remove the lab containers and network while keeping checkpoint and
savepoint state in the named volume:

```bash
docker compose -f training/flink/compose.yaml down
```

To delete the named volume too, only after you no longer need its checkpoints
or savepoints:

```bash
docker compose -f training/flink/compose.yaml down -v
```

The second command permanently removes Flink state for this Compose project.
It does not delete Docker images or affect any cloud resources.

## Completion checklist

- [ ] Explain the JobManager / TaskManager roles and the task-slot model.
- [ ] Start the local cluster and submit `TopSpeedWindowing`.
- [ ] Find the job ID and inspect its graph and task states.
- [ ] Observe at least one completed checkpoint and explain why it exists.
- [ ] Stop and restore the TaskManager; record recovery evidence.
- [ ] Create a savepoint, stop the job, and restore the same job from it.
- [ ] Explain backpressure using evidence instead of guessing at memory.
- [ ] Stop the cluster and distinguish `down` from `down -v`.

Continue with the [Spark exercises](labs.md) when you are ready for the next
project-specific topic.
