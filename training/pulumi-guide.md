# Pulumi and AWS Infrastructure as Code

This guide explains how to use Pulumi with the optional sample in
[`../infra/pulumi/`](../infra/pulumi/). The AWS example manages a private S3
bucket with security and data-management settings, a short-retention CloudWatch
log group, and an SQS queue for asynchronous messages. AWS APIs create
account-visible resources and may incur charges; versioned objects, SQS
requests, and CloudWatch ingestion/storage are billable.

> **Use an explicitly approved disposable AWS account or isolated sandbox.**
> Do not run `pulumi up`, `destroy`, or refresh operations against a personal,
> production, shared, or unknown account. Confirm the AWS account and region
> before every Pulumi command. Never place long-lived access keys in Pulumi
> configuration, source files, shell history that is shared, or chat.

## What is Pulumi?

Pulumi is an Infrastructure as Code (IaC) platform that creates and manages
cloud resources using general-purpose programming languages. This project uses
Python, but Pulumi also supports TypeScript, JavaScript, Go, C#, Java, and
YAML. The Pulumi engine and provider plugins translate a program's declared
resources into operations against a cloud or managed-service API.

Infrastructure as Code means infrastructure definitions are stored in source
files, reviewed like application code, and deployed through repeatable commands
or automation. Instead of manually selecting resources in an AWS Console, the
desired state is described in code and applied through the Pulumi CLI.

Pulumi is commonly used to provision and manage:

- AWS resources such as S3 buckets, EC2 instances, VPC networks, IAM roles,
  load balancers, EKS clusters, databases, and monitoring services.
- Kubernetes clusters and Kubernetes objects through Kubernetes providers.
- Cloud networking, DNS, certificates, secrets, and identity integrations.
- Application and infrastructure dependencies in the same codebase.
- Disposable environments, platform templates, and shared infrastructure.
- Reusable internal abstractions that expose approved parameters to application
  teams.

The sample in this repository demonstrates a core workflow: declare a private
S3 bucket, apply security and versioning controls, create a CloudWatch log
group and SQS queue, configure required and optional values, preview changes,
deploy, inspect resources, and remove them safely.

### Why use Pulumi?

- **General-purpose languages:** Python features such as functions, classes,
  package imports, type checking, unit tests, and normal development tools can
  all be used to describe and validate infrastructure.
- **Preview and review:** `pulumi preview` shows intended additions, updates,
  replacements, and deletions before `pulumi up` applies them.
- **State tracking:** Pulumi records logical-to-real resource relationships,
  provider IDs, outputs, and dependencies.
- **Dependency management:** Pulumi creates and deletes dependent resources in
  the required order. In this project, the public-access block takes the bucket
  ID as an input.
- **Reuse and composition:** Components and libraries can package tested
  infrastructure patterns behind a smaller interface.
- **Automation:** Pulumi can run in CI/CD or platform tooling with controlled
  identities and policy checks.
- **Drift detection:** Refresh and preview operations can reveal resources that
  differ from provider state or prior Pulumi state.
- **Multiple providers:** Pulumi supports AWS, Azure, Google Cloud, Kubernetes,
  Datadog, GitHub, and many other APIs.
- **Secrets support:** Approved backends can encrypt stack configuration and
  provider secrets instead of relying on plaintext values.

These benefits do not provide automatic correctness or safety. Pulumi still
requires tested code, least-privilege credentials, peer review, state controls,
policy checks, and review of destructive plans.

### Pulumi versus imperative scripts

An imperative script describes individual steps, such as checking whether a
bucket exists and then calling AWS APIs to create it and a public-access block.
The script must manage retries, ordering, partial failures, and cleanup.

Pulumi is declarative: the program declares resources and inputs, while Pulumi
compares desired resources with provider and stack state. The engine plans
additions, updates, replacements, and deletions. This reduces custom state logic,
but it does not remove the need for error handling or recovery.

### Pulumi versus Terraform and template tools

Pulumi and Terraform both maintain infrastructure state and preview changes.
Terraform commonly uses HCL, whereas Pulumi allows supported general-purpose
languages. Jsonnet and Helm template configuration and manifests, but they do
not maintain Pulumi-style cloud resource state. CloudFormation is AWS-native
and uses AWS-managed stack state and templates.

Choose a tool based on existing cloud platforms, team skills, approval process,
state-backend requirements, policy tooling, and provider support. Using several
tools to manage the same resources can create ownership conflicts and drift.

### Important Pulumi concepts

| Concept | Meaning |
|---|---|
| Project | A Pulumi program and its metadata. [`Pulumi.yaml`](../infra/pulumi/Pulumi.yaml) identifies this project's name and Python runtime. |
| Stack | An independently configured deployment of a project. Development, test, and production stacks need separate state and approved identities. |
| Provider | A plugin that communicates with an API, such as the AWS or Kubernetes provider. |
| Resource | An infrastructure object declared in code, such as an S3 bucket or public-access block. |
| Configuration | A stack-specific value such as `bucketName`. Plain configuration can contain non-secret values. |
| Secret | Sensitive stack configuration protected by an approved backend. Never commit secrets to source or chat. |
| State | Records logical resources, provider IDs, dependencies, outputs, and provider metadata for a stack. |
| Preview | A plan comparing desired program output with provider and stack state. |
| Update | The operation that applies approved changes and records the resulting state. |
| Dependency | A relationship that ensures resources are created or deleted in the required order. |
| Drift | Provider state that differs from Pulumi's last state or declared configuration. |
| Refresh | An operation that reads provider state and previews or applies updates to Pulumi state. |
| Component | A reusable Pulumi abstraction that groups resources and exposes a smaller interface. |

### Benefits and limitations in practice

Pulumi can improve reuse, code review, testability, and consistency, especially
for teams already using Python or another supported language. It can package
common patterns and apply them across environments.

It also requires state-backend governance, dependency management, credential and
policy controls, provider compatibility, and careful review of complex plans.
Replacing stateful resources can destroy data, and deleting state or ownership
can leave real infrastructure unmanaged. Real infrastructure changes require
change approval, monitoring, rollback or recovery planning, and clear ownership.

## 1. Learning objectives

After completing this guide, you should be able to explain:

- The difference between a project, stack, provider, resource, and state.
- How configuration and secrets move between the operator and the program.
- Why `preview` does not prove that `up` will be harmless.
- How replacement, dependency, drift, refresh, import, and state recovery work.
- Why bucket names must be globally unique and how to clean up safely.

## 2. Understand the sample

The project metadata is in [`../infra/pulumi/Pulumi.yaml`](../infra/pulumi/Pulumi.yaml).
It names the project `shop-platform-training` and declares a Python runtime.
Python dependencies are declared in
[`../infra/pulumi/requirements.txt`](../infra/pulumi/requirements.txt):

```text
pulumi>=3.0,<4.0
pulumi-aws>=6.0,<7.0
```

The implementation is in
[`../infra/pulumi/__main__.py`](../infra/pulumi/__main__.py). It:

1. Reads required `bucketName` and optional `environment` values from Pulumi
   configuration.
2. Creates an `aws.s3.BucketV2` named `training-artifacts` with
   `force_destroy=False`, so Pulumi will not automatically remove objects to
   empty the bucket during deletion.
3. Creates an S3 public-access block, bucket-owner-enforced ownership,
   server-side encryption, and versioning.
4. Attaches a bucket policy that denies requests not using HTTPS.
5. Creates an empty CloudWatch log group at `/training/orders-api` with
   seven-day retention. The application is not configured to publish logs to
   this group.
6. Creates a standard SQS queue with SQS-managed encryption, one-day message
   retention, a 30-second visibility timeout, and 10-second long polling.
7. Adds training and environment tags and exports resource identifiers for
   inspection.

The program creates eight AWS resources. SQS has no instance to keep running,
but requests and data transfer may be billable under current AWS pricing.
Messages are retained for one day unless consumed and deleted sooner. Bucket
versioning can increase S3 storage charges as older object versions accumulate.
The CloudWatch log group has seven-day retention, but ingesting logs into
CloudWatch can incur separate charges.

The bucket name is required. It is not inferred or assigned from a random value.
S3 bucket names are globally unique across AWS, so choose a unique value such
as:

```text
training-orders-<personal-training-suffix>-<random-short-value>
```

Use lowercase letters, numbers, and hyphens only. Do not use the name of a
production service or include account IDs, customer names, or secrets.

## 3. Prerequisites

On macOS, install the CLIs with Homebrew, then confirm they are available:

```bash
brew install pulumi awscli jq
pulumi version
aws --version
python3 --version
```

If zsh was already open during installation and a command is still reported as
missing, refresh its command lookup:

```zsh
rehash
command -v pulumi
command -v aws
```

For a generated AWS Python project, use a current Python version supported by
the Pulumi SDK available to your machine. In this training environment, Python
3.9 caused pip to select Pulumi SDK 3.201.0 while the Homebrew CLI was 3.279.0.
The CLI runner then expected a runtime symbol that SDK did not provide. Use a
newer interpreter such as Python 3.12 and create a fresh virtual environment:

```zsh
brew install python@3.12
cd /path/to/my-project
mv venv venv-py39-backup
/opt/homebrew/bin/python3.12 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python --version
python -m pip show pulumi pulumi-aws
```

Confirm the Pulumi SDK version is compatible with the installed CLI. If the
generated project already uses a newer Python virtual environment, do not
recreate it unnecessarily.

You also need:

- An approved disposable AWS account.
- Permission to create and manage the S3 bucket and its configuration resources,
  the CloudWatch log group, and an SQS queue.
- An AWS region selected in the current credential profile.
- A confirmed Pulumi state backend.
- Network access to the Pulumi backend and AWS APIs.

Do not proceed if you cannot identify both the AWS account and the Pulumi state
backend owner.

## 4. Configure AWS access safely

Follow these steps in order, in the same terminal that will run Pulumi.

### Step 1: Choose an approved account and profile

Ask your AWS administrator for an approved disposable account, role, region,
and authentication method. Do not use a personal or production account for
this exercise. List configured profile names:

```bash
aws configure list-profiles
```

### Step 2: Authenticate with an approved method

For an AWS IAM Identity Center (SSO) profile:

```bash
aws configure sso --profile <approved-disposable-profile>
aws sso login --profile <approved-disposable-profile>
```

For the AWS CLI browser sign-in flow, if approved by your organization:

```bash
aws login
```

Alternatively, use an administrator-approved `credential_process` or
role-assumption profile. Do not copy access keys or session tokens into chat,
source files, shell commands, or screenshots. `pulumi login` logs into the
Pulumi state backend; it is separate from AWS authentication.

### Step 3: Select the profile and region

```bash
export AWS_PROFILE=<approved-disposable-profile>
export AWS_REGION=us-east-1
export AWS_DEFAULT_REGION=us-east-1
```

Replace the placeholder with your actual profile name; do not include angle
brackets. Use the region approved for the disposable account.

### Step 4: Verify the AWS identity

Use the regional STS endpoint:

```bash
aws sts get-caller-identity --region us-east-1
```

Confirm locally that the account and role are the approved disposable ones.
Do not paste the returned account ID or ARN into chat. Do not continue until
this command succeeds for the intended account.

### Step 5: Check DNS and configure regional STS

The training environment encountered a case where DNS returned NXDOMAIN for
`sts.us.amazonaws.com` but resolved `sts.us-east-1.amazonaws.com`. Check both:

```bash
nslookup sts.us.amazonaws.com
nslookup sts.us-east-1.amazonaws.com
```

If only the regional hostname resolves, configure the AWS CLI profile to use
regional STS endpoints:

```bash
aws configure set sts_regional_endpoints regional --profile "$AWS_PROFILE"
aws configure get sts_regional_endpoints --profile "$AWS_PROFILE"
aws sts get-caller-identity --region "$AWS_REGION"
```

With the intended Pulumi stack selected in the project directory, set and
verify the provider's STS region:

```bash
pulumi stack
pulumi config set aws:stsRegion "$AWS_REGION"
pulumi config get aws:stsRegion
```

If the regional hostname also fails DNS resolution, reconnect the approved
network or VPN, or contact the network administrator. Do not hardcode IP
addresses, disable TLS verification, or bypass credential validation.

### Step 6: Run a read-only preview

Only after identity verification and DNS checks succeed:

```bash
pulumi preview
```

Review the account, region, resource names, and planned operations. Do not run
`pulumi up` until the preview succeeds and you understand every proposed
change.

| Error | Meaning and next check |
|---|---|
| `zsh: command not found: aws` | Install AWS CLI, then run `rehash` and `command -v aws`. |
| `No valid credential sources found` | Authenticate with the approved profile and verify the identity with regional STS. |
| `lookup sts.us.amazonaws.com: no such host` | Check DNS; if regional STS resolves, configure regional STS for the CLI and Pulumi provider. |
| `context canceled` following a provider error | Resolve the earlier provider diagnostic; cancellation is often a downstream symptom. |
| Wrong AWS account returned | Stop; select the approved profile/account and verify again. |

When finished, clear shell overrides:

```bash
unset AWS_PROFILE AWS_REGION AWS_DEFAULT_REGION
```

## 5. Understand state before creating a stack

Pulumi state records which logical resources map to real cloud resource IDs.
State is not only a cache. It determines:

- What `preview` believes already exists.
- What `destroy` may delete.
- What Pulumi considers replaced or updated.
- Whether refresh detects external changes.

Never delete or edit state manually. For a team environment, use an approved
state backend with access controls and locking. Examples include Pulumi Cloud
or an approved backend integration. Do not use a personal or unowned backend
for shared infrastructure.

Sign in or select the backend before moving to the project:

```bash
pulumi login
pulumi whoami
pulumi whoami --json
```

On a machine with a custom backend, use the organization's approved login
command instead of sending state to an unknown backend. If this output does
not identify an expected user or organization, stop and resolve it.

If you choose the local backend for a personal training stack, initialize it
with:

```bash
pulumi login --local
```

Local state is for an isolated exercise, not team or production infrastructure.
If the stack uses passphrase-based encryption, Pulumi requires the same
passphrase for commands that read encrypted stack configuration. Enter it
without putting it in shell history:

```zsh
read -s "PULUMI_CONFIG_PASSPHRASE?Enter the Pulumi config passphrase: "
export PULUMI_CONFIG_PASSPHRASE
```

Keep it set in this terminal while running Pulumi commands, then clear it:

```zsh
unset PULUMI_CONFIG_PASSPHRASE
```

Do not share or commit the passphrase. If you have lost it, stop and follow the
selected backend's recovery procedure; do not delete stack state to bypass
encryption.

## 6. Create an isolated stack

For the repository's S3 example, change to its Pulumi project directory. On
macOS, use Python 3.12 when available to avoid an old interpreter selecting an
older Pulumi SDK:

```bash
cd /path/to/Training/infra/pulumi
python3.12 -m venv venv
source venv/bin/activate
python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt
```

On Windows PowerShell, activate the virtual environment with:

```powershell
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If you created a project with `pulumi new aws-python`, work from that generated
project directory instead (for this user's example,
`/path/to/Training/infra/pulumi/my-project`). Inspect
`Pulumi.yaml`, `requirements.txt`, and `__main__.py` before running commands.
The AWS template contains a real AWS resource declaration; do not assume that
scaffolding the project is local-only. If `pulumi new` offers to perform an
initial update, decline until AWS authentication and preview review are
complete.

Check which stack is already selected before initializing another:

```bash
pulumi stack
pulumi stack ls
```

If no disposable stack exists, create and select one. Use the same stack name
consistently for config, previews, updates, and cleanup:

```bash
pulumi stack init training-local
pulumi stack select training-local
```

If `pulumi stack` already shows the intended stack, do not initialize a
duplicate. Never change backends or stack names just to bypass an error; first
confirm where the current state is stored.

List stack configuration without treating this output as secret proof:

```bash
pulumi config
```

If stack configuration contains secret values, never print or copy them into a
ticket or chat. Pulumi Cloud and approved passphrase-based backends have
specific secret-management behavior; use the organization-approved process.

## 7. Set the unique bucket name

Set the required plain configuration value:

```bash
pulumi config set bucketName training-orders-<unique-suffix>
```

Validate it from the project:

```bash
pulumi config get bucketName
```

Do not use `pulumi config set --secret bucketName`. The bucket name is not a
secret and should remain visible in configuration when it is useful for
operations and review.

Set an optional tag value. The program defaults to `training` if this setting
is absent:

```bash
pulumi config set environment training-demo
pulumi config get environment
```

Changing this value updates resource tags; it does not change the S3 bucket
name or the CloudWatch log group name.

If `<unique-suffix>` contains angle brackets, replace the placeholder and
rerun the command literally. Verify that the bucket name is globally available
only as part of an authorized AWS operation. A failed or existing bucket name
is safer to investigate than trying alternate names repeatedly from a script.

## 8. Run a preview

Preview before deployment:

```bash
pulumi preview
```

A preview shows planned additions, updates, replacements, deletions, and
exports. For a fresh stack, expect eight resources:

- `training-artifacts`: the S3 bucket.
- `training-artifacts-public-access-block`: blocks public access.
- `training-artifacts-ownership-controls`: enforces bucket-owner ownership.
- `training-artifacts-encryption`: enables S3-managed AES256 encryption.
- `training-artifacts-versioning`: retains object versions.
- `training-artifacts-tls-only-policy`: denies non-HTTPS requests.
- `orders-api-log-group`: a CloudWatch log group with seven-day retention.
- `orders-events-queue`: an encrypted standard SQS queue.

Review:

- AWS account and provider context.
- Exact bucket name.
- Whether the operation is `create`, `update`, `replace`, or `delete`.
- Whether tags are correct.
- Whether public access remains blocked and insecure transport is denied.
- Whether versioning or encryption settings are enabled.
- Whether the CloudWatch retention period is seven days.
- Whether any resource is unexpectedly being replaced or removed.

A preview is generated from the program and current state. It does not execute
all provider behavior and does not prove that the AWS credentials or policies
will succeed.

If an older stack previously managed the optional EC2 example from an earlier
version of this sample, review the migration preview carefully: Pulumi may
propose deleting the EC2 instance and security group while creating the SQS
queue. Do not approve that plan until you confirm those resources are safe to
remove.

## 9. Inspect the Python program

Before deployment, read the resource definitions:

```bash
sed -n '1,220p' __main__.py
```

Key points:

- `pulumi.Config().require("bucketName")` makes the stack fail if the setting
  is missing.
- `bucket=bucket_name` requests the exact S3 bucket name.
- `force_destroy=False` is a safety control against deleting a populated bucket.
- Passing `bucket.id` into each S3 configuration resource makes those
  resources depend on the bucket.
- Public access block properties block public ACLs and bucket policies.
- Bucket-owner-enforced ownership disables ACL-based ownership differences.
- AES256 server-side encryption protects new objects at rest; existing object
  encryption is not retroactively changed by this setting.
- Versioning retains prior object versions. This can aid recovery but adds
  storage charges; deleting an object in a versioned bucket usually adds a
  delete marker rather than removing all versions.
- The bucket policy denies requests that use insecure transport. It does not
  grant access; callers still need IAM permissions.
- `environment` is a non-secret stack setting used for resource tags.
- Exports expose selected names and identifiers through stack outputs.
- The CloudWatch log group is only created as an empty destination; a log agent,
  application integration, and IAM permissions would be needed to send logs.
- The SQS queue uses SQS-managed encryption. Its URL and ARN are exported for
  sending and receiving messages.
- The SQS visibility timeout hides a received message temporarily while a
  consumer processes it. A consumer must delete the message to prevent it from
  becoming visible again after the timeout.

Discuss this mapping with the operator before deployment: Pulumi's logical
resource name, such as `training-artifacts`, is not necessarily the global AWS
bucket name.

## 10. Deploy safely

Only after review and identity confirmation, deploy:

```bash
pulumi up
```

Read the proposed diff again at the prompt. The first explicit confirmation
must occur before resources are created. Do not bypass confirmation in a
shared or unfamiliar environment.

After deployment, inspect outputs:

```bash
pulumi stack output
pulumi stack output bucket_name
pulumi stack output bucket_arn
pulumi stack
```

Verify externally that AWS reports the same resources and settings. The
commands are read-only and use the selected AWS profile and region:

```bash
aws s3api get-public-access-block \
  --bucket "$(pulumi stack output bucket_name)"

aws s3api get-bucket-ownership-controls \
  --bucket "$(pulumi stack output bucket_name)"

aws s3api get-bucket-encryption \
  --bucket "$(pulumi stack output bucket_name)"

aws s3api get-bucket-versioning \
  --bucket "$(pulumi stack output bucket_name)"

aws s3api get-bucket-policy-status \
  --bucket "$(pulumi stack output bucket_name)"

aws s3api get-bucket-location \
  --bucket "$(pulumi stack output bucket_name)"

aws logs describe-log-groups \
  --log-group-name-prefix /training/orders-api
```

Use the AWS account and region identified before deployment. Do not publish
bucket objects or add a bucket policy to expose the training bucket publicly.

### Practice SQS queue operations

The Pulumi program creates a standard SQS queue without provisioning an EC2
instance, AMI, VPC, or subnet. Standard SQS queues provide asynchronous
messaging: a producer sends a message, a consumer receives and processes it,
then deletes it. Messages that are not deleted become visible again after the
visibility timeout. Standard queues provide at-least-once delivery, so
consumers should be safe to run more than once.

The queue uses SQS-managed encryption, retains messages for one day, uses a
30-second visibility timeout, and enables 10-second long polling. Its AWS name
includes the Pulumi stack name to reduce collisions between training stacks.
The queue has no policy that grants cross-account access. Use the same approved
AWS profile and region used for Pulumi:

```bash
QUEUE_URL="$(pulumi stack output orders_queue_url)"
printf '%s\n' "$QUEUE_URL"
```

Send a harmless training message:

```bash
aws sqs send-message \
  --queue-url "$QUEUE_URL" \
  --message-body '{"event":"training-order-created","order_id":"demo-001"}' \
  --region "$AWS_REGION"
```

Receive one message. Save the response locally so the body and receipt handle
come from the same receive operation:

```bash
RECEIVED="$(aws sqs receive-message \
  --queue-url "$QUEUE_URL" \
  --wait-time-seconds 10 \
  --visibility-timeout 30 \
  --max-number-of-messages 1 \
  --output json \
  --region "$AWS_REGION")"
printf '%s\n' "$RECEIVED" | jq .
```

While the message is invisible, another receive may return no message. If the
consumer fails to delete it, SQS makes it visible again after the timeout. For
this lab, delete the received message using its receipt handle:

```bash
RECEIPT_HANDLE="$(printf '%s' "$RECEIVED" | jq -r '.Messages[0].ReceiptHandle // empty')"
if [ -n "$RECEIPT_HANDLE" ]; then
  aws sqs delete-message \
    --queue-url "$QUEUE_URL" \
    --receipt-handle "$RECEIPT_HANDLE" \
    --region "$AWS_REGION"
else
  printf 'No message was received; nothing to delete.\n'
fi
```

The receipt handle is specific to that receive operation; do not reuse an old
receipt handle after receiving the message again. Avoid sending real customer
data or secrets. SQS request volume and data transfer may be billable under
current pricing.

Check queue attributes and confirm the message was deleted:

```bash
aws sqs get-queue-attributes \
  --queue-url "$QUEUE_URL" \
  --attribute-names All \
  --query 'Attributes.{ApproximateNumberOfMessages:ApproximateNumberOfMessages,VisibilityTimeout:VisibilityTimeout,MessageRetentionPeriod:MessageRetentionPeriod,SqsManagedSseEnabled:SqsManagedSseEnabled}' \
  --output table \
  --region "$AWS_REGION"
```

Expected: `ApproximateNumberOfMessages` should return to `0`; the queue should
show the 30-second visibility timeout, 86400-second retention period, and
SQS-managed encryption. Approximate queue counts can be eventually consistent.

### Practice an in-place configuration update

The `environment` setting is applied as a tag to the bucket and log group.
Change it and inspect the planned diff:

```bash
pulumi config set environment training-demo
pulumi preview --diff
```

Confirm that the plan updates tags without replacing the bucket or deleting
other resources. If it proposes replacement or deletion, stop and investigate.
After reviewing the diff, apply the update:

```bash
pulumi up --diff
pulumi stack output environment
```

Restore the original tag value as another reviewed update:

```bash
pulumi config set environment training
pulumi preview --diff
pulumi up --diff
```

This demonstrates a common Pulumi operation cycle: edit config, preview,
review, apply, and verify outputs.

### Perform a small S3 object operation

Only after the bucket is deployed and the account/profile is confirmed, create
a harmless temporary text object:

```bash
printf 'Pulumi S3 training object\n' > /tmp/pulumi-training-object.txt
BUCKET_NAME="$(pulumi stack output bucket_name)"
aws s3 cp /tmp/pulumi-training-object.txt \
  "s3://${BUCKET_NAME}/training/pulumi-training-object.txt"
aws s3api head-object \
  --bucket "$BUCKET_NAME" \
  --key training/pulumi-training-object.txt
aws s3api list-object-versions \
  --bucket "$BUCKET_NAME" \
  --prefix training/pulumi-training-object.txt
```

The `head-object` response includes a version ID because versioning is enabled.
Uploading the same key again creates another version. A normal delete creates
a delete marker; earlier versions remain stored and may continue to incur
charges. Avoid repeated uploads and do not place real or sensitive data in this
training bucket.

For the deletion exercise, inspect the exact key and versions first:

```bash
aws s3api list-object-versions \
  --bucket "$BUCKET_NAME" \
  --prefix training/pulumi-training-object.txt
```

If the listing contains exactly the one temporary object version and no other
versions or delete markers for that key, remove that exact version:

```bash
aws s3api delete-object \
  --bucket "$BUCKET_NAME" \
  --key training/pulumi-training-object.txt \
  --version-id <EXACT_VERSION_ID_FROM_LISTING>
```

Replace the placeholder with the reported version ID. If you uploaded more
than once or created delete markers, remove each matching version and marker
one at a time using its exact ID. Do not use a broad recursive delete. Confirm
the versions are gone before `pulumi destroy`; `force_destroy=False`
intentionally prevents Pulumi from emptying the bucket automatically.

## 11. Practice read-only operations

Check the stack and resource inventory:

```bash
pulumi stack
pulumi stack ls
pulumi stack output
pulumi resource
```

Refresh state from the provider to detect external changes:

```bash
pulumi refresh --preview-only
```

Use a separate real refresh and review its diff only when the team is prepared
to compare provider state with Pulumi state:

```bash
pulumi refresh
```

Do not refresh over state that belongs to an unverified owner. A refresh can
identify or remove deleted resources from Pulumi state, depending on provider
behavior. Review its diff and understand the state backend's audit process.

## 12. Add a controlled update

Use a scratch change in a Git branch or copy of the project. For example, add
an environment tag to `tags` and preview it:

```python
    tags={
        "purpose": "training",
        "managed-by": "pulumi",
        "environment": "training",
    },
```

Run:

```bash
pulumi preview
pulumi up
```

Expected: AWS updates the bucket tags. Pulumi should not replace the bucket
unless the provider or a name-changing property requires it.

Review whether the change is in-place or a replacement. A replacement may
create and remove resources and can cause data loss for stateful services.
For this bucket, changing `bucketName` is likely to require or appear as a
replacement. Do not change it casually.

## 13. Understand drift

Drift means provider state differs from the last successfully recorded Pulumi
state or desired configuration. Causes include:

- Manual AWS Console changes.
- Another automation tool changing the resource.
- Partially completed operations.
- External deletion or recreation.
- AWS provider behavior or API normalization.

Create one approved drift exercise by changing a non-destructive tag or public
access setting in the AWS Console or with an approved CLI command. Then run:

```bash
pulumi refresh --preview-only
pulumi preview
```

Do not create drift in a shared account. Record whether Pulumi proposes to
revert the external change or whether it considers the resource deleted or
replaced.

## 14. State locking and concurrency

Only one process should apply changes to the same stack. Concurrency can split
state updates or cause conflicting resource operations. In environments with
locking, a lock should prevent a second update. If a lock appears stale,
follow the backend's recovery procedure and have the stack owner release it.

Do not force or delete state locks to work around an unknown process. First
identify:

- Who owns the lock.
- Whether an update is still running.
- Whether the stack is in a consistent provider state.
- Whether output, provider, and state records match a recent operation.

## 15. Recovery scenarios

### Preview-only failure

If `pulumi preview` fails:

- Confirm the virtual environment contains the required packages.
- Run `python3 -m pip check`.
- Verify AWS credentials and account identity.
- Confirm the provider can reach AWS.
- Confirm `bucketName` is configured.
- Inspect the exact Pulumi and provider error before changing code.

### Update failure

If `pulumi up` fails:

1. Do not immediately rerun it or switch accounts.
2. Read whether resources were created, updated, or partially completed.
3. Run `pulumi stack` and `pulumi stack export` for evidence if approved.
4. Use `pulumi refresh --preview-only` to inspect provider state.
5. Remove the most likely partial resource only through a reviewed Pulumi
   operation or an approved AWS cleanup procedure.

### Stack state recovery

For backups, state exports, or recovery, use the procedures of the selected
Pulumi backend. State may contain secret ciphertext or resource IDs and should
be handled as sensitive infrastructure data.

Avoid these practices:

- Manually editing exported JSON.
- Deleting resources from state to hide a real dependency.
- Switching the stack to a new backend to escape an existing resource.
- Rerunning deployment without determining what already exists.

A failed operation can leave provider resources and state in differing states.
Preserve evidence and ask the stack owner to reconcile it.

## 16. Teardown

Before destroying, confirm:

- The AWS account and profile match the disposable account.
- The stack name is the disposable training stack.
- The bucket name matches the intended training bucket.
- The bucket is empty.
- The SQS queue contains no messages that need to be retained.
- No objects, automation, or other workloads depend on the stack.
- The bucket is not protected by an organizational policy.

Confirm the bucket name:

```bash
aws sts get-caller-identity
pulumi stack
pulumi stack output bucket_name
```

Preview destruction:

```bash
pulumi destroy --preview-only
```

If the bucket is empty and the queue has no messages that need to be retained:

```bash
pulumi destroy
```

If objects were accidentally or intentionally added, `force_destroy=False`
will prevent successful automatic deletion. List objects before deciding:

```bash
BUCKET_NAME="$(pulumi stack output bucket_name)"
aws s3api list-objects-v2 --bucket "$BUCKET_NAME"
```

Do not use a blanket recursive delete against the wrong bucket. Remove objects
only if they belong to this training exercise and policy permits it. After
objects are removed, rerun `pulumi destroy` and review the final diff.

Remove the local Pulumi stack record after confirming cloud cleanup:

```bash
pulumi stack rm training-local
```

Do not remove the stack if destruction did not finish successfully. Keep the
stack and backend state until the AWS resources are confirmed absent.

To remove the local Python environment:

```bash
cd /path/to/Training
rm -rf infra/pulumi/venv
```

On Windows PowerShell, deactivate and remove the virtual environment only
after confirming teardown:

```powershell
Deactivate
Remove-Item -Recurse -Force .\infra\pulumi\venv
```

## 17. Troubleshooting

| Symptom | Check |
|---|---|
| `config requires bucketName` | Set `pulumi config set bucketName <unique-name>` in the intended stack. |
| `BucketAlreadyExists` | Choose another globally unique name. Confirm it was not created by another stack. |
| `No valid credential sources found` | Authenticate using the approved AWS SSO/profile or credential process, set `AWS_PROFILE` in the same terminal, then verify with `aws sts get-caller-identity`. Do not retry until this succeeds for the disposable account. |
| AWS region error | Check `AWS_REGION`/`AWS_DEFAULT_REGION`, the selected profile, and provider configuration. |
| `AccessDenied` on SQS | Confirm the identity has the required queue permissions and that the selected queue, account, and region are correct. |
| Message appears again after receive | This is expected if it was not deleted before the visibility timeout expired. Receive it again and delete it using the latest receipt handle. |
| State lock or concurrent update | Identify the active owner and wait or follow backend recovery; do not force it blindly. |
| Preview has replacements | Inspect the changed property and avoid continuing if replacement would cause data loss. |
| Refresh proposes deletion | Confirm the AWS resource was externally deleted or is visible in the account/region. |
| Bucket cannot destroy | The bucket may contain objects because `force_destroy=False`; list and remove training objects only. |
| Unexpected AWS account | Stop immediately and switch to the approved disposable profile and stack. |

## 19. Local Docker lab

Use the Docker provider when the goal is to manage containers directly in Docker
Desktop. The sample is in
[`../infra/pulumi-docker/`](../infra/pulumi-docker/). It creates a Docker
network, builds the project image, and starts `orders-api` on port 8080.

Pulumi providers communicate with Docker Desktop through the local Docker daemon.
Confirm Docker is running before creating a Pulumi stack:

```bash
cd /path/to/Training
docker info
cd infra/pulumi-docker
python3 -m venv venv
source venv/bin/activate
python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt
pulumi login --local
pulumi stack init docker-local
pulumi stack select docker-local
```

On Windows PowerShell, activate the environment with:

```powershell
cd C:\path\to\Training\infra\pulumi-docker
py -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
pulumi login --local
pulumi stack init docker-local
pulumi stack select docker-local
```

`pulumi login --local` is suitable for a disposable self-contained lab. It stores
state locally rather than sending it to an external backend. Do not use local
state for shared infrastructure.

Preview and apply the container resources:

```bash
pulumi preview
pulumi up
```

The program builds [`../Dockerfile`](../Dockerfile) using the project root
as the build context, tags the image as `pulumi-shop-orders-api:training`, creates
a Docker network named `pulumi-training`, and starts `pulumi-orders-api`.

Verify the container and application:

```bash
docker ps --filter name=pulumi-orders-api
docker logs pulumi-orders-api --tail=30
curl -i http://localhost:8080/healthz
curl -i http://localhost:8080/readyz
```

Test that Pulumi detects a configuration or external change:

```bash
pulumi refresh --preview-only
pulumi preview
```

Try replacing or stopping the container only through one reviewed mechanism:

```bash
docker stop pulumi-orders-api
pulumi refresh --preview-only
pulumi preview
```

Do not stop it manually and then immediately run `pulumi up` without reviewing
whether Pulumi considers it recreated or deleted. This demonstrates the
separation between provider state and local runtime state.

Preview and destroy local Docker resources:

```bash
pulumi destroy --preview-only
pulumi destroy
pulumi stack rm docker-local
cd /path/to/Training
rm -rf infra/pulumi-docker/venv
```

The Docker provider project can expose Docker socket or daemon operations. Run
it only on a machine where Docker Desktop is an approved disposable environment;
container tooling is trusted code and should not be granted to unapproved
workloads.

## 20. Local Kubernetes lab

Use the Kubernetes provider to manage Kubernetes objects in Docker Desktop
Kubernetes or another local cluster. The sample is in
[`../infra/pulumi-kubernetes/`](../infra/pulumi-kubernetes/). It creates the
Namespace, ServiceAccount, ConfigMap, Role, RoleBinding, Deployment, and Service
through Pulumi.

Build an image that the local Docker Desktop cluster can use:

```bash
cd /path/to/Training
docker build -t shop-orders-api:training .
docker context show
kubectl config current-context
kubectl get nodes
```

`kubectl config current-context` should identify the intended local cluster,
such as `docker-desktop`. Do not point this project at a production context.
The Kubernetes provider's `context="docker-desktop"` setting in
[`../infra/pulumi-kubernetes/__main__.py`](../infra/pulumi-kubernetes/__main__.py)
requires that context to exist.

Create the local Pulumi environment:

```bash
cd infra/pulumi-kubernetes
python3 -m venv venv
source venv/bin/activate
python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt
pulumi login --local
pulumi stack init kubernetes-local
pulumi stack select kubernetes-local
pulumi config set appReady true
```

Preview and apply:

```bash
pulumi preview
pulumi up
```

Review every resource creation in the diff, especially names in the `training`
namespace. Pulumi and `kubectl apply -f k8s/base/` should not manage the same
objects simultaneously. Choose one ownership path for the exercise. Using both
can produce repeated updates and ownership ambiguity.

Verify Kubernetes state:

```bash
kubectl get namespace training
kubectl get serviceaccount,role,rolebinding,configmap -n training
kubectl get deployment,pods,service,endpointslices -n training
kubectl -n training rollout status deployment/orders-api
kubectl -n training get deployment orders-api \
  -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'
```

Start a port-forward and test the API:

```bash
kubectl port-forward -n training service/orders-api 8080:80
```

Keep it open in one terminal. In another terminal:

```bash
curl -i http://localhost:8080/healthz
curl -i http://localhost:8080/readyz
curl -i http://localhost:8080/orders
```

Practice a controlled configuration update:

```bash
cd /path/to/Training/infra/pulumi-kubernetes
pulumi config set appReady false
pulumi preview
pulumi up
kubectl -n training rollout status deployment/orders-api
curl -i http://localhost:8080/healthz
curl -i http://localhost:8080/readyz
kubectl get endpointslices -n training
```

Expected: `/healthz` remains 200, `/readyz` becomes 503, the replacement Pod
is not ready, and the Service should have no ready endpoint. Restore it:

```bash
pulumi config set appReady true
pulumi preview
pulumi up
kubectl -n training rollout status deployment/orders-api
kubectl get pods,endpointslices -n training
curl -i http://localhost:8080/healthz
curl -i http://localhost:8080/readyz
```

Practice refresh and drift only in the local namespace:

```bash
kubectl patch configmap orders-api-config -n training \
  --type merge -p '{"data":{"APP_READY":"false"}}'
pulumi refresh --preview-only
pulumi preview
```

Stop before applying if the diff is unexpected. Reconcile through the Pulumi
configuration rather than manually editing objects as the normal workflow:

```bash
pulumi config set appReady true
pulumi up
```

This teaches which resource is source-controlled and which external change is
being detected as drift.

Preview and destroy the Pulumi Kubernetes resources:

```bash
pulumi destroy --preview-only
pulumi destroy
pulumi stack rm kubernetes-local
cd /path/to/Training
rm -rf infra/pulumi-kubernetes/venv
```

If Pulumi reports resources it cannot delete or shows unexpected cluster
objects, stop and inspect `kubectl get` plus `pulumi stack` before retrying.
Do not remove a stack while resources may still exist.

## 21. Local vs AWS Pulumi workflows

| Area | Docker provider | Kubernetes provider | AWS provider |
|---|---|---|---|
| Target | Docker daemon | Kubernetes API | AWS APIs |
| Credentials | Docker Desktop/daemon access | kubeconfig and context | AWS identity and region |
| State | Pulumi stack state | Pulumi stack state | Pulumi stack state |
| Typical check | Container, network, logs | Pods, probes, Service endpoints | AWS resource and IAM checks |
| Sample cleanup | `pulumi destroy` removes containers/network | `pulumi destroy` removes Kubernetes objects | `pulumi destroy` removes approved S3 resources |
| Main risk | Container ownership and daemon trust | Wrong cluster/context or object ownership | Wrong account/region or state deletion |

The AWS example remains separately covered in this guide. Use `pulumi login --local`
for the Docker and Kubernetes labs unless your organization provides an approved
shared state backend.

## 22. Completion checklist

- I confirmed the AWS account and region before preview or deployment.
- I confirmed the Pulumi backend and selected the disposable stack.
- I set a globally unique S3 bucket name only in the stack configuration.
- I reviewed `preview` and the resource diff before `up`.
- I verified the bucket and public-access block in AWS.
- I understand why tags can update in place but changing `bucketName` can replace.
- I understand that state is sensitive infrastructure metadata.
- I previewed and ran teardown, or documented why the environment is not disposable.
- I did not expose AWS credentials or secrets in source, chat, or tickets.

## 23. Next topic

Continue with **AWS Basics**: IAM, EC2, VPC, S3, EKS, load balancers, and
CloudWatch. Trace one request from identity and network routing through an
application and back to monitoring, while keeping production credentials out
of the lab.