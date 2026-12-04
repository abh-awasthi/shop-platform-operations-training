"""Optional, deliberately small AWS Pulumi exercise: create a private S3 bucket."""

import pulumi
import pulumi_aws as aws

config = pulumi.Config()
bucket_name = config.require("bucketName")

bucket = aws.s3.BucketV2(
    "training-artifacts",
    bucket=bucket_name,
    force_destroy=False,
    tags={
        "purpose": "training",
        "managed-by": "pulumi",
    },
)




aws.s3.BucketPublicAccessBlock(
    "training-artifacts-public-access-block",
    bucket=bucket.id,
    block_public_acls=True,
    block_public_policy=True,
    ignore_public_acls=True,
    restrict_public_buckets=True,
)

pulumi.export("bucket_name", bucket.bucket)
pulumi.export("bucket_arn", bucket.arn)
