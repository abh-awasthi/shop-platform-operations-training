# Training labs

Use a disposable local cluster such as kind or minikube for Kubernetes work.
Do not run the optional AWS exercises in a personal or production account. Each
exercise should end with evidence: a command/output, query, screenshot, or short
incident note.

## Priority 1 — critical

1. **Kubernetes architecture, Pods, Deployments, Services, networking, RBAC**
   - Draw the control-plane / worker-node path for a pod deployment.
   - Build the image, load it into your local cluster, apply `k8s/base/`, and
     trace a request from client -> ClusterIP Service -> Pod.
   - Compare `kubectl get pod,deploy,svc,endpointslice -n training`; inspect
     labels/selectors and explain why a Service has (or lacks) endpoints.
   - Run `kubectl auth can-i get configmaps --as=system:serviceaccount:training:orders-api -n training`.
     Change a Role rule in a scratch copy, recheck, and restore least privilege.
2. **Kubernetes debugging**
   - Follow the step-by-step [Kubernetes Debugging guide](kubernetes-debugging-guide.md).
   - Follow the [K9s guide and lab](k9s-guide.md) to inspect the local workload
     in read-only mode, observe a readiness failure, and verify recovery.
   - Set `APP_READY` to `false` in the ConfigMap and observe pod readiness and
     Service endpoints. Inspect `describe`, events, and logs; restore it to true.
   - In a scratch deployment, use a deliberately invalid image tag to produce
     `ImagePullBackOff`, then recover with a known local image.
   - Discuss how `OOMKilled` is distinguished from an application exception:
     inspect `lastState`, previous logs, events, and resource metrics. Do not
     intentionally exhaust a shared machine's memory.
   - From a diagnostic pod, resolve `orders-api.training.svc.cluster.local`.
     Check namespace, Service, endpoints, and CoreDNS before changing DNS.
3. **Git/GitHub and multi-repository workflow**
   - Create a feature branch, make a small change, commit, open a PR, and review
     it. Practice a clean rebase and resolve a conflict in a disposable branch.
   - Use `training/repo-catalog.csv` to trace a change to `catalog-api` through
     dependent components; identify owners and required integration checks.
4. **Spinnaker**
   - Follow the step-by-step [Spinnaker guide](spinnaker-guide.md).
   - Walk through the stages in `spinnaker/pipeline.json`: deploy, verify, and
     manual approval. Map the immutable image artifact from CI to deployment.
   - In a non-production Spinnaker account, replace placeholders, deploy to a
     disposable namespace, inspect stage context on a failure, and rehearse a
     rollback to the prior known-good artifact.
5. **CI/CD**
   - Review `.github/workflows/ci.yml`; explain triggers, permissions, tests,
     image build, and the missing publish/deploy stages.
   - Add artifact tagging by commit SHA and discuss how to promote the same
     artifact across environments without rebuilding it.
6. **Linux administration**
   - On the host, use `ps`, `top`, `ss -lntp`, `df -h`, `free -h`, `id`,
     `journalctl`, and `systemctl` where available. Relate each to an incident
     symptom; distinguish host processes from container processes.
7. **Bash scripting**
   - Follow the step-by-step [Bash Scripting guide](bash-scripting-guide.md).
   - Run `scripts/healthcheck.sh`; inspect `scripts/triage.sh` for strict mode,
     quoted variables, exit codes, and command dependencies.
   - Add a bounded retry to a local script and ensure failure is still visible.
   - Practice `grep`, `awk`, `sed`, `curl`, and `jq` against captured sample
     output; avoid piping away the command's exit status accidentally.
8. **Splunk**
   - Follow the step-by-step [Splunk guide](splunk-guide.md).
   - Forward sample JSON application logs to a training index, set the correct
     index/sourcetype in `splunk/orders.spl`, and run the searches.
   - Build a dashboard panel for error counts and an alert with a threshold
     appropriate to the lab traffic. Explain time range and false positives.
9. **Production debugging / incident management**
   - Use `training/incidents.jsonl`. State customer impact, start an incident
     timeline, assign an incident lead, form a hypothesis, mitigate, verify, and
     write follow-up actions. Separate facts from guesses and preserve evidence.

## Priority 2 — very important

10. **Helm**
    - Render with `helm template training helm/orders/`; inspect generated
      selectors, probes, resource settings, and service target port.
    - Install in the local cluster, override replica count/readiness using
      `--set`, then practice `helm history` and rollback.
11. **Jsonnet / libsonnet**
    - Follow the step-by-step [Jsonnet / libsonnet guide](jsonnet-guide.md).
    - Evaluate `jsonnet/deployment.libsonnet`, compare generated resources
      with the base Kubernetes manifests, and change a shared value in
      `orders.libsonnet` using a scratch copy.
12. **Pulumi**
    - Follow the step-by-step [Pulumi guide](pulumi-guide.md).
    - For Docker Desktop, use `infra/pulumi-docker/` to build and run the API
      container through a separate local stack.
    - For Docker Desktop Kubernetes, use `infra/pulumi-kubernetes/` to create
      the Namespace, workload, and Service through a separate local stack.
    - Read `infra/pulumi/__main__.py`; run `pulumi preview` only after selecting
      a disposable AWS account/profile, setting a unique `bucketName`, and
      understanding the state backend. Review the diff before any `up`.
    - Discuss stack config/secrets, state locking, drift, recovery, and explicit
      teardown. The AWS sample adds S3 encryption, versioning, ownership,
      public-access and TLS controls, a short-retention CloudWatch log group,
      and an encrypted SQS queue.
    - Send, receive, and delete a harmless SQS message. Explain visibility
      timeout, long polling, message retention, and at-least-once delivery.
13. **AWS basics**
    - Follow the step-by-step [AWS Basics guide](aws-basics-guide.md).
    - Whiteboard IAM roles/policies, EC2, VPC/subnets/routes/security groups,
      S3, EKS, load balancers, and CloudWatch as an end-to-end request path.
    - Trace which identity provisions infrastructure versus which workload
      identity accesses AWS. Never place long-lived credentials in a pod.
14. **Python**
    - Follow the step-by-step [Python guide](python-guide.md).
    - Trace request parsing and validation in `app/main.py`; run tests, introduce
      a failing input case, and use the standard-library debugger/logs to locate
      the behavior. Explain why this demo's in-memory list is not durable.
15. **Authentication and authorization**
    - Follow the detailed [Authentication & Authorization guide](authentication-authorization-guide.md).
    - Inspect the `orders-api` ServiceAccount, Role, and RoleBinding; use
      `kubectl auth can-i` to verify its exact permissions.
    - In a disposable local cluster, add and remove the guide's temporary
      namespace-scoped ConfigMap list permission; verify cleanup.
    - Distinguish Kubernetes RBAC from application end-user authentication and
      design API token validation and resource authorization tests.
16. **Prometheus**
    - Follow the complete [Prometheus install and integration guide](prometheus-guide.md).
    - Run the API and Prometheus with Docker Compose; confirm the target is UP,
      generate valid and invalid requests, and query the counters with PromQL.
    - Stop the API container briefly, observe scrape failure, restore it, and
      explain counter resets, labels/cardinality, and the missing latency
      histogram.
17. **Grafana**
    - Follow the end-to-end [Grafana guide](grafana-guide.md) to start Grafana,
      Prometheus, and the API with Docker Compose.
    - Use the hands-on [Java metrics, dashboards, and alerts guide](java-grafana-guide.md)
      to explore JVM metrics, synthetic traffic, and Prometheus alert states.
    - Verify the provisioned Prometheus datasource and dashboard. Generate
      valid/invalid orders, explain the four panels, and add a stat panel.
    - Diagnose a scrape outage and discuss alert-rule evaluation versus
      notification delivery.
18. **Networking**
    - Follow the hands-on [Networking guide](networking-guide.md) to trace
      DNS, TCP, HTTP/HTTPS, ports, Docker networking, and load balancing.
    - Stop and restore the Java metrics demo; identify the failing layer using
      curl, container DNS/TCP checks, Prometheus targets, and service state.
    - Inspect a Kubernetes Service selector and endpoints if a local cluster
      is available; distinguish internal ClusterIP from external ingress.

## Priority 3 — project-specific and scale-out

19. **Apache Flink**: follow the hands-on
    [Flink guide](flink-guide.md) to start a local cluster, submit a streaming
    example, inspect checkpoints, create/restore a savepoint, and observe
    TaskManager recovery and backpressure. Do not use the order API as a
    Flink source.
20. **Apache Spark**: inspect a sample Spark UI or captured event log. Identify
    driver vs executor failures, skew, shuffle pressure, and memory symptoms;
    propose evidence-based changes rather than raising memory blindly.
21. **Java**: follow the [Java metrics and Grafana guide](java-grafana-guide.md)
    to inspect a small Java HTTP service, use JVM/request metrics, trigger
    synthetic errors and latency, and investigate Prometheus alert states.
22. **Go**: read a small HTTP handler or dependency client, trace returned
    errors and context cancellation, and explain how a goroutine leak appears.
23. **Rust**: read a Result/Option-based handler, trace error propagation with
    `?`, and distinguish compile-time ownership errors from runtime failures.
24. **Datadog**: map the Prometheus/log signals to Datadog metrics, logs, APM,
    service maps, monitors, and alert routing. This repository does not require
    or configure a Datadog account.
25. **Custom monitoring tool development**: design a small collector that
    polls `/healthz` and `/metrics`, applies timeouts, exports its own health,
    and avoids high-cardinality labels. Add a dashboard/API contract before
    implementing the collector.
26. **Microservices architecture**: draw checkout -> orders -> inventory ->
    warehouse events; label synchronous calls, asynchronous events, ownership,
    retries, timeouts, idempotency, and failure boundaries.
27. **Managing ~50 repositories / 20–30 components**: extend the synthetic
    `repo-catalog.csv` toward the real inventory; record owner, criticality,
    dependencies, deployment unit, dashboards, and runbooks. Practice blast
    radius and coordinated version/release planning without assuming one repo
    equals one service.

## Completion checklist

- Can explain what changed and how the artifact reaches the runtime.
- Can diagnose from evidence across application, container, cluster, and
  monitoring layers.
- Can distinguish liveness, readiness, and startup behavior.
- Can state the blast radius, mitigation, verification, rollback, and follow-up
  for a simulated incident.
- Can identify which examples are local, illustrative, or require isolated
  cloud/vendor infrastructure.
