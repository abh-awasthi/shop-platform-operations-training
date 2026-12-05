"""Training example for S3, CloudWatch, and an SQS queue."""

import json

import pulumi
import pulumi_aws as aws  # type: ignore[reportMissingImports]

config = pulumi.Config()
bucket_name = config.require("bucketName")
environment = config.get("environment") or "training"

# Create the bucket with an explicit name and tags. force_destroy=False keeps
# Pulumi from automatically emptying the bucket, which protects stored data.
bucket = aws.s3.BucketV2(
    "training-artifacts",
    bucket=bucket_name,
    force_destroy=False,
    tags={
        "purpose": "training",
        "managed-by": "pulumi",
        "environment": environment,
    },
)

# Block public ACLs and bucket policies at the bucket level.
public_access_block = aws.s3.BucketPublicAccessBlock(
    "training-artifacts-public-access-block",
    bucket=bucket.id,
    block_public_acls=True,
    block_public_policy=True,
    ignore_public_acls=True,
    restrict_public_buckets=True,
)

# Make the bucket owner authoritative for every uploaded object; ACLs are
# disabled so access is managed through IAM and bucket policies instead.
ownership_controls = aws.s3.BucketOwnershipControls(
    "training-artifacts-ownership-controls",
    bucket=bucket.id,
    rule=aws.s3.BucketOwnershipControlsRuleArgs(
        object_ownership="BucketOwnerEnforced",
    ),
)

# Encrypt new objects at rest with S3-managed AES256 encryption.
encryption = aws.s3.BucketServerSideEncryptionConfigurationV2(
    "training-artifacts-encryption",
    bucket=bucket.id,
    rules=[
        aws.s3.BucketServerSideEncryptionConfigurationV2RuleArgs(
            apply_server_side_encryption_by_default=(
                aws.s3.BucketServerSideEncryptionConfigurationV2RuleApplyServerSideEncryptionByDefaultArgs(
                    sse_algorithm="AES256",
                )
            ),
        )
    ],
)

# Retain prior object versions for recovery. Old versions use storage too.
versioning = aws.s3.BucketVersioningV2(
    "training-artifacts-versioning",
    bucket=bucket.id,
    versioning_configuration=aws.s3.BucketVersioningV2VersioningConfigurationArgs(
        status="Enabled",
    ),
)

# Create an empty destination for future application logs and expire events
# after seven days. This resource alone does not configure log delivery.
log_group = aws.cloudwatch.LogGroup(
    "orders-api-log-group",
    name="/training/orders-api",
    retention_in_days=7,
    tags={
        "purpose": "training",
        "managed-by": "pulumi",
        "environment": environment,
    },
)

# Deny plain-HTTP S3 requests. This policy does not grant access; callers still
# need an IAM permission that allows the requested operation.
tls_only_policy = aws.s3.BucketPolicy(
    "training-artifacts-tls-only-policy",
    bucket=bucket.id,
    policy=bucket.arn.apply(
        lambda arn: json.dumps(
            {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Sid": "DenyInsecureTransport",
                        "Effect": "Deny",
                        "Principal": "*",
                        "Action": "s3:*",
                        "Resource": [arn, f"{arn}/*"],
                        "Condition": {
                            "Bool": {
                                "aws:SecureTransport": "false",
                            }
                        },
                    }
                ],
            }
        )
    ),
    opts=pulumi.ResourceOptions(depends_on=[public_access_block]),
)

# Create a standard SQS queue so the lab can practice asynchronous messaging
# without provisioning a server, VPC, subnet, or AMI. Long polling reduces
# empty receives; encryption is managed by SQS.
orders_queue = aws.sqs.Queue(
    "orders-events-queue",
    name=f"training-orders-events-{pulumi.get_stack()}",
    message_retention_seconds=86400,
    visibility_timeout_seconds=30,
    receive_wait_time_seconds=10,
    sqs_managed_sse_enabled=True,
    tags={
        "purpose": "training",
        "managed-by": "pulumi",
        "environment": environment,
    },
)


# Export resource attributes so they can be inspected with `pulumi stack output`.
pulumi.export("bucket_name", bucket.bucket)
pulumi.export("bucket_arn", bucket.arn)
pulumi.export("environment", environment)
pulumi.export("bucket_versioning", versioning.versioning_configuration.status)
pulumi.export("bucket_encryption", encryption.id)
pulumi.export("bucket_ownership_controls", ownership_controls.id)
pulumi.export("bucket_policy", tls_only_policy.id)
pulumi.export("log_group_name", log_group.name)
pulumi.export("orders_queue_name", orders_queue.name)
pulumi.export("orders_queue_url", orders_queue.url)
pulumi.export("orders_queue_arn", orders_queue.arn)
