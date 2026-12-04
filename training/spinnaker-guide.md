# Spinnaker Training Guide

This guide covers Spinnaker using the project's pipeline example at
[`../spinnaker/pipeline.json`](../spinnaker/pipeline.json).

> **Do not run this pipeline as-is.** It contains placeholder Kubernetes account
> and image values. It is a teaching example, not a fully configured or
> production-ready Spinnaker pipeline. Use only a disposable training cluster
> and an image available to that cluster if you later configure a real Spinnaker
> environment.

## What Spinnaker does

Spinnaker is a continuous-delivery (CD) platform. A pipeline describes a series
of stages that move an application artifact through deployment and verification
steps. Spinnaker coordinates delivery; it does not replace the Kubernetes
Deployment, Service, or Pod.

For this project, the intended delivery path is:

```text
build and test image
        ↓
select an immutable image reference
        ↓
deploy manifest to the training Kubernetes account
        ↓
verify the rollout and app health
        ↓
human approval before promotion
```

The current sample has a deploy stage, a precondition stage, and a manual
judgment stage. It does not have a build stage, artifact trigger, automated
health-check stage, or promotion/deploy-to-production stage.

## Important terms

| Term | Meaning |
|---|---|
| Application | Spinnaker grouping for pipelines and delivery configuration. The sample names it `shop-platform-training`. |
| Pipeline | The overall delivery workflow. The sample is named `shop-orders-api-training`. |
| Stage | One action or gate in a pipeline, such as deploying a manifest or waiting for approval. |
| Artifact | A versioned input to delivery, commonly a container image. Prefer an immutable image digest over a mutable tag. |
| Trigger | An event or schedule that starts a pipeline. The sample has no triggers. |
| Account | A configured target such as a Kubernetes account. The sample account is a placeholder. |
| Execution | One run of a pipeline, with status and logs for its stages. |
| Manual judgment | A human pause/gate that requires an explicit decision to continue. |

## Read the sample pipeline

Open [`../spinnaker/pipeline.json`](../spinnaker/pipeline.json).

### Top-level settings

```json
{
  "schema": "v2",
  "name": "shop-orders-api-training",
  "application": "shop-platform-training",
  "limitConcurrent": true,
  "keepWaitingPipelines": false,
  "stages": [],
  "triggers": []
}
```

| Property | Purpose |
|---|---|
| `schema` | Identifies the pipeline definition format. |
| `name` | Pipeline name. |
| `application` | Spinnaker application that owns the pipeline. |
| `limitConcurrent` | Avoids running multiple executions of this pipeline concurrently. |
| `keepWaitingPipelines` | Controls handling of executions waiting behind a concurrent run. |
| `stages` | Ordered stage definitions and their dependency graph. |
| `triggers` | Events that automatically start the pipeline; empty means none are defined here. |

The exact import/export workflow and schema details can differ between
Spinnaker versions and installations. Treat this JSON as an example to inspect;
validate it against the target installation before importing it.

### Stage 1: Deploy training

The first stage is named `Deploy training` and has type `deployManifest`.

Important fields:

| Property | Meaning |
|---|---|
| `refId` | Unique identifier for this stage within the pipeline. |
| `requisiteStageRefIds` | Stage IDs that must finish before this stage can run. An empty list means no earlier stage dependency is declared. |
| `account` | Target Kubernetes account. `REPLACE_WITH_TRAINING_KUBERNETES_ACCOUNT` is a placeholder and must not be used literally. |
| `cloudProvider` | Identifies the provider used by the stage; here it is Kubernetes. |
| `source` | Indicates that the manifest is embedded as text in this example. |
| `manifests` | Kubernetes objects to submit. The sample includes a Deployment. |

The embedded Deployment uses:

- Namespace `training`
- One replica
- Label and selector `app: orders-api`
- An image placeholder, `REPLACE_WITH_IMMUTABLE_IMAGE_REFERENCE`
- Container port `8080`
- A readiness probe at `/readyz`

The image placeholder must be replaced with a real image reference that the
target cluster can pull. In a real delivery flow, the selected image should
identify the exact build being promoted. A registry digest such as
`registry.example/orders-api@sha256:...` is immutable; a tag such as `latest`
can point to different image contents later.

The sample embedded manifest is intentionally much smaller than the full
project manifest in [`../k8s/base/app.yaml`](../k8s/base/app.yaml). It omits
the Service, ConfigMap, ServiceAccount, resource settings, and several security
settings. Do not treat it as a replacement for the complete app configuration.

### Stage 2: Verify rollout

The second stage has type `checkPreconditions`, a `refId` of `verify`, and
depends on the `deploy` stage through `requisiteStageRefIds`.

Its expression checks whether the deployment stage reports success. This is a
basic stage gate; it is **not** a comprehensive application-health check.

A more complete deployment verification should establish evidence such as:

- The Kubernetes Deployment rollout completed.
- The expected number of replicas are available.
- The Service has ready endpoints.
- `/healthz` and `/readyz` return healthy responses.
- Recent logs and metrics show no unexpected failure.

The exact Spinnaker stage types and expressions available for these checks
depend on the installation and configured integrations.

### Stage 3: Manual promotion approval

The final sample stage has type `manualJudgment` and depends on `verify`.
It pauses for a human to review deployment health, logs, metrics, and rollback
readiness.

In a training or production process, the approver should know:

- Which artifact and environment were deployed.
- What evidence was checked.
- How to stop promotion if checks fail.
- Which known-good version to restore if rollback is required.

This sample only shows an approval point; it does not define a later promotion
stage.

## Exercise 1: Trace the pipeline graph

Without changing the file, answer:

1. What starts the pipeline automatically?
2. Which stage deploys the Kubernetes manifest?
3. What must finish before `Verify rollout` can run?
4. What does the verification expression actually check?
5. At which point does a human need to decide?
6. Which values must be replaced before a real execution could be attempted?

Useful commands:

```bash
cd /path/to/Training
python3 -m json.tool spinnaker/pipeline.json
```

`python3 -m json.tool` checks JSON syntax only. It does not verify that a
Spinnaker server accepts the schema or that referenced accounts and images exist.

## Exercise 2: Artifact trace

The local image built for the Kubernetes lab is `shop-orders-api:training`.
Trace the following delivery questions on paper:

1. Where was this image built?
2. How would a shared Spinnaker instance access it?
3. Is the tag immutable?
4. How would the pipeline identify exactly the same image that passed tests?
5. What must be configured for the Kubernetes cluster to pull the image?

For a real shared environment, publish the image to an approved registry and
pass a digest or another immutable reference to the deployment stage. A local
Docker Desktop image name is not automatically available to a remote Spinnaker
service or remote Kubernetes cluster.

## Exercise 3: Plan failure diagnosis

For each situation, identify the stage evidence to inspect before making a
change:

| Symptom | First investigation |
|---|---|
| Pipeline cannot find the Kubernetes account | Check the account name and Spinnaker account configuration. |
| Deployment cannot pull the image | Check the rendered image reference, registry reachability, and pull credentials. |
| Deployment stage succeeds but Pods are not ready | Inspect the Kubernetes Deployment, Pods, events, probes, and endpoints. |
| Verification stage fails | Read its evaluated expression, stage context, and the preceding deployment result. |
| Pipeline waits for approval | Confirm the reviewer, evidence, and explicit continue/stop decision. |
| A rollout introduces a regression | Stop further promotion, identify the last known-good artifact, and follow the approved rollback procedure. |

Do not infer the root cause from a stage's red/failed status alone. Use the
execution details and the target cluster's events, status, and logs.

## Optional live Spinnaker exercise

Only do this if your organization provides a configured, disposable Spinnaker
environment and Kubernetes training account. This repository does not install
or configure Spinnaker.

Before attempting an execution:

1. Confirm the Spinnaker version and its supported pipeline import method.
2. Confirm the configured Kubernetes account targets a disposable cluster and
   namespace.
3. Publish the tested image to a registry accessible by that cluster.
4. Replace the account and image placeholders with approved values.
5. Review the complete manifest and permissions with the environment owner.
6. Validate the pipeline definition using the target Spinnaker installation.
7. Execute manually first; do not add an automatic trigger yet.
8. Inspect every stage's input, output, status, and logs.
9. Verify the app through Kubernetes status and HTTP checks.
10. Practice rollback only in the disposable environment.

Do not paste credentials, tokens, or secrets into the pipeline JSON or this
training repository.

## Completion checklist

- I can distinguish a pipeline, stage, trigger, artifact, account, and execution.
- I can trace the dependency order through the three sample stages.
- I understand that stage success is not the same as end-to-end application
  health.
- I can explain why the sample account and image placeholders prevent direct
  execution.
- I can describe how one tested immutable artifact should move through
  environments.
- I know how to inspect a failed stage and verify a recovery.

## What follows this topic

After Spinnaker, the next topic in the requested sequence is **CI/CD**: build
and deployment pipeline stages, triggers, artifacts, and troubleshooting.
