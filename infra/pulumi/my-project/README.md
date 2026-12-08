# AWS Pulumi Training Project

This project provisions a private S3 bucket with security controls, a
CloudWatch log group, and an encrypted SQS queue. It is separate from the
parent `infra/pulumi` project: it has its own Pulumi project name, stack
configuration, virtual environment, and state. Do not manage the same AWS
resources from both projects.

> Use only an approved disposable AWS account and role. AWS resources can incur
> charges. Review every preview and never deploy to an unknown or production
> account.

## What it creates

The program in [`__main__.py`](./__main__.py) creates eight resources:

- An S3 bucket with public access blocked, bucket-owner-enforced ownership,
  AES256 encryption, versioning, and an HTTPS-only deny policy.
- A CloudWatch log group with seven-day retention. It does not configure an
  application or agent to send logs.
- A standard SQS queue with SQS-managed encryption, one-day retention,
  30-second visibility timeout, and 10-second long polling.

The S3 bucket name must be globally unique. `force_destroy=False` means Pulumi
will not empty the bucket automatically. Versioned objects, SQS requests, and
CloudWatch ingestion/storage may incur charges.

## Prepare the project

Use the project’s Python environment and confirm its versions:

```bash
cd /path/to/Training/infra/pulumi/my-project
source venv/bin/activate
pulumi version
python --version
python -m pip show pulumi pulumi-aws
```

The Pulumi SDK version should be compatible with the Pulumi CLI. This project
uses the versions constrained in [`requirements.txt`](./requirements.txt).

Authenticate using the approved non-root AWS profile and region. Example for
an organization-provided IAM Identity Center profile:

```bash
aws sso login --profile training
export AWS_PROFILE=training
export AWS_REGION=us-east-1
export AWS_DEFAULT_REGION=us-east-1
aws sts get-caller-identity
```

Replace `training` and `us-east-1` with values supplied by your administrator.
Stop if the identity check fails or returns an unexpected account or root
identity. Never use root credentials or commit credentials to this project.

## Select and configure a stack

List available stacks and explicitly select the intended training stack:

```bash
pulumi stack ls
pulumi stack select training-local
pulumi stack
```

If `training-local` is not the stack you intend to use, select the approved
stack instead. Each stack has independent configuration and state.

Set the stack’s required bucket name and AWS region. Replace the example bucket
name with a globally unique name:

```bash
pulumi config set bucketName training-orders-your-unique-suffix
pulumi config set aws:region us-east-1
pulumi config set aws:stsRegion us-east-1
pulumi config get bucketName
pulumi config get aws:region
```

Pulumi automatically namespaces `bucketName` under this project name,
`my-project`. If the program reports missing
`my-project:bucketName`, check that you are in this directory, the intended
stack is selected, and `pulumi config get bucketName` succeeds.

## Preview before any deployment

Check the current account and planned operations:

```bash
aws sts get-caller-identity
pulumi config
pulumi preview --diff
```

For a brand-new stack, the preview should add the eight resources listed above.
If the stack already has resources from an earlier exercise, carefully inspect
every proposed create, update, replace, and delete. In particular, do not
approve a preview that proposes deleting buckets or other resources unless you
have confirmed they are disposable and any data is backed up.

Only after verifying the account, region, bucket name, and entire preview,
deploy interactively:

```bash
pulumi up --diff
```

Inspect outputs after deployment:

```bash
pulumi stack output
pulumi stack output bucket_name
pulumi stack output orders_queue_url
pulumi stack output orders_queue_arn
```

Use the parent
[`training/pulumi-guide.md`](../../../training/pulumi-guide.md) for additional
Pulumi concepts, AWS authentication troubleshooting, and SQS
send/receive/delete operations.

## Destroy safely

Destroy only this stack after verifying the account, stack, bucket contents,
and SQS messages. Preview first:

```bash
pulumi destroy --preview-only
```

If the plan includes only intended disposable training resources and the S3
bucket is empty, destroy interactively:

```bash
pulumi destroy
```

Keep the stack state until the AWS resources have been confirmed absent. Do not
manually delete resources or remove state to bypass a failed destroy.
