"""An AWS Python Pulumi program"""

import pulumi
from pulumi_aws import s3

# Create an AWS resource (S3 Bucket)
bucket = s3.Bucket('my-bucket2')

bucket2 = s3.Bucket('my-bucket-test2')

# Export the name of the bucket
pulumi.export('bucket_name', bucket.id)
pulumi.export('bucket2_name', bucket2.id)
