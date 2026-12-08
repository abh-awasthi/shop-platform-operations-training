# AWS Basics: IAM, Networking, Storage, Compute, and Monitoring

This guide introduces the AWS services used in common application operations:
IAM, VPC networking, S3, SQS, EC2, load balancers, and CloudWatch. Work through
the sections in order and connect each service to the sample order API and
Pulumi exercises in this repository.

> **Safety first:** Use only an AWS account and role explicitly approved for
> training. Most commands in this guide are read-only, but AWS access and some
> services can incur charges. Do not create, modify, or delete resources in a
> personal, production, shared, or unknown account. Never paste credentials,
> session tokens, customer data, or sensitive account output into source code,
> chat, or screenshots.

## Learning goals

By the end, you should be able to:

- Identify which AWS identity the CLI is using and explain how IAM policies
  grant or deny access.
- Trace a request through a VPC, subnet, route table, security group, and load
  balancer.
- Explain the difference between S3 object storage and SQS message queues.
- Describe what an EC2 instance is and how its network access is controlled.
- Find useful logs, metrics, and alarms in CloudWatch.
- Relate cloud identity and network boundaries to an application workload.

## AWS request path at a glance

An application request and its supporting AWS operations cross several layers:

```text
Operator or workload
        |
        | AWS identity: IAM role/session + policy evaluation
        v
AWS API (for example S3, SQS, EC2, CloudWatch)

Client
  |
  v
DNS -> Load balancer -> VPC route/security controls -> Application
                                                    |       |
                                                    v       v
                                                   S3      SQS
                                                    |
                                                    v
                                              CloudWatch
```

IAM answers **who can call which AWS API**. VPC networking controls **which
systems can communicate over the network**. They are separate controls: a
permitted network path does not grant IAM access, and IAM permission does not
make a blocked network path work.

## 1. Prepare a safe CLI session

Install the AWS CLI if it is not already available:

```bash
# macOS with Homebrew
brew install awscli

aws --version
```

Authenticate using the organization-approved method, such as IAM Identity
Center (AWS SSO) or a short-lived role session. Do not create long-lived access
keys for this lab. If your administrator has configured a named SSO profile,
sign in and select it in this terminal:

```bash
aws sso login --profile <APPROVED_PROFILE>
export AWS_PROFILE=<APPROVED_PROFILE>
export AWS_REGION=<APPROVED_REGION>
```

Replace placeholders with values from the account administrator. Do not type
the angle brackets literally. Confirm the selected profile and region, then
verify the identity:

```bash
aws configure list
aws sts get-caller-identity
printf 'Profile: %s\nRegion: %s\n' "$AWS_PROFILE" "$AWS_REGION"
```

Check the returned account number and ARN against the approved training
account. Stop if they do not match. The ARN helps distinguish a federated or
assumed role session from a user identity. Do not infer identity from the
profile name alone.

`aws configure list` shows where settings come from; never share its output
without reviewing it. Do not use `aws configure` to store personal or production
access keys for this exercise.

## 2. IAM: identity, policy, and least privilege

IAM (Identity and Access Management) governs access to AWS APIs and resources.
Keep these concepts distinct:

- **Principal:** an identity making a request, such as a federated user session,
  an assumed role, or an AWS service.
- **Role:** an identity with permissions that an authorized principal or
  service can assume. Roles are preferred for people and workloads over
  distributing long-lived keys.
- **Identity-based policy:** permissions attached to a user, group, or role.
- **Resource-based policy:** permissions attached to a resource, such as an S3
  bucket or SQS queue.
- **Trust policy:** a role policy that says which principals may assume that
  role. It is not the role's permission policy.
- **Explicit deny:** an applicable explicit deny overrides an allow.

Access is not decided by one policy alone. Depending on the request, AWS can
evaluate identity policies, resource policies, permissions boundaries,
organization service control policies, session policies, and other controls.
An `AccessDenied` error should be diagnosed by checking the exact principal,
action, resource, and relevant policy layers—not by adding broad permissions.

### 2.1 Inspect your current identity

Run the identity check from section 1 and record only the account ID and ARN in
your private lab notes. Explain:

1. Is the session an assumed role or another principal type?
2. Which account does it belong to?
3. Which role or identity was expected for this lab?
4. Does the session have an expiration or need renewal?

`get-caller-identity` reports the identity that signed the request. It does
not list all permissions that identity has.

### 2.2 Reason about a permission

For each operation in a ticket or runbook, write down:

```text
Principal:
AWS action:
Resource:
Required conditions:
Expected result:
```

Example: sending a training event to one queue requires an SQS send action
against that queue's ARN; it does not require administrator access or access
to every queue in the account. Reading an S3 object is distinct from listing
all buckets or changing bucket policies.

Use the AWS Console's IAM policy evaluation tools or an administrator-approved
policy simulator when you need to test a proposed policy. A simulation is not
a substitute for reviewing organization policies, resource policies, and
conditions in the actual account.

### 2.3 Troubleshoot `AccessDenied`

When an AWS call is denied:

1. Capture the exact service, operation, resource ARN/name, region, timestamp,
   and request ID if present. Redact tokens and sensitive resource data.
2. Verify the principal again with `aws sts get-caller-identity`.
3. Verify that the command targets the expected profile, account, and region.
4. Check whether the identity policy allows the exact action and resource.
5. Check resource policies, trust relationships, permission boundaries, session
   policies, and organization guardrails as applicable.
6. Look for an explicit deny or a condition that does not match.
7. Ask the account owner to make the smallest approved correction.

Do not “fix” an access problem by attaching `AdministratorAccess`, using the
root account, disabling a guardrail, or copying credentials from another user.

## 3. VPC and network basics

A VPC is a logically isolated network in one AWS region. Common parts include:

- **Subnet:** an IP range inside a VPC in one Availability Zone.
- **Route table:** rules that direct traffic to local VPC addresses, a NAT
  gateway, an internet gateway, or another approved destination.
- **Internet gateway:** provides a route between a VPC and the public internet;
  a subnet needs a suitable route, and a resource also needs appropriate
  addressing and security rules to be reachable.
- **NAT gateway:** allows resources in a private subnet to initiate certain
  outbound internet connections without directly accepting unsolicited
  internet connections. NAT gateways can incur hourly and data-processing
  charges.
- **Security group:** stateful virtual firewall attached to a network interface
  or resource. Inbound and outbound rules should be narrowly scoped.
- **Network ACL:** stateless subnet-level filter. Return traffic must be
  explicitly allowed.
- **VPC endpoint:** private connectivity to supported AWS services without
  routing that traffic through the public internet.

“Public subnet” is shorthand, not a property that makes every resource public.
Routes, public addressing, security-group rules, network ACLs, application
listeners, and DNS all need to line up for a path to work.

### 3.1 Inspect network resources (read-only)

After confirming the account and region, list VPCs:

```bash
aws ec2 describe-vpcs \
  --query 'Vpcs[].{VpcId:VpcId,Cidr:CidrBlock,Default:IsDefault}' \
  --output table \
  --region "$AWS_REGION"
```

If your administrator has approved a VPC for the lab, inspect only that VPC's
subnets:

```bash
aws ec2 describe-subnets \
  --filters Name=vpc-id,Values=<APPROVED_VPC_ID> \
  --query 'Subnets[].{SubnetId:SubnetId,AZ:AvailabilityZone,Cidr:CidrBlock,MapPublicIP:MapPublicIpOnLaunch}' \
  --output table \
  --region "$AWS_REGION"
```

Inspect its route tables and security groups by VPC ID:

```bash
aws ec2 describe-route-tables \
  --filters Name=vpc-id,Values=<APPROVED_VPC_ID> \
  --query 'RouteTables[].{RouteTableId:RouteTableId,Associations:Associations[].SubnetId,Routes:Routes[].{Destination:DestinationCidrBlock,Gateway:GatewayId,Nat:NatGatewayId}}' \
  --output json \
  --region "$AWS_REGION"

aws ec2 describe-security-groups \
  --filters Name=vpc-id,Values=<APPROVED_VPC_ID> \
  --query 'SecurityGroups[].{GroupId:GroupId,Name:GroupName,Ingress:IpPermissions,Egress:IpPermissionsEgress}' \
  --output json \
  --region "$AWS_REGION"
```

Use an approved VPC identifier, not a guessed value. Do not share full network
inventories outside the organization. For each path, draw:

```text
source -> DNS -> route table -> security group/NACL -> destination listener
```

Check return traffic and ports in both directions. Security groups are
stateful; network ACLs are stateless. A route to an internet gateway alone does
not make a host reachable.

### 3.2 Trace an HTTP request

For a web request, troubleshoot layer by layer:

1. **DNS:** does the name resolve to the expected endpoint?
2. **TCP:** can the client connect to the target port?
3. **TLS:** do the certificate, hostname, and trust chain match?
4. **HTTP:** does the listener accept the method and path?
5. **Application:** is the service healthy and ready?
6. **Dependencies:** can the application reach S3, SQS, and its other
   dependencies using its workload identity?

Use `curl -v https://<APPROVED_HOSTNAME>/healthz` only against a host you are
authorized to test. Record the first failing layer; do not make unrelated
firewall changes.

## 4. S3: object storage

Amazon S3 stores objects in buckets. It is not a mounted filesystem by default.
Objects have keys, data, metadata, and (when enabled) versions. Common
operational controls include:

- Block Public Access and a policy that grants only intended principals.
- Encryption at rest and TLS for requests in transit.
- Versioning and lifecycle rules with a retention/cost plan.
- Logging, tags, and monitoring that match data sensitivity and policy.

The Pulumi project creates a private training bucket with public-access
controls, ownership enforcement, encryption, versioning, and an HTTPS-only
deny policy. It also sets `force_destroy=False`, so non-empty buckets need
intentional cleanup.

Read the [Pulumi guide](pulumi-guide.md) for the approved deployment workflow
and S3 object exercise. Its examples require an explicitly approved disposable
account, a unique bucket name, and a reviewed preview before deployment.

When troubleshooting an S3 error, distinguish:

- `AccessDenied`: IAM, bucket policy, organization controls, or encryption-key
  policy may deny the call.
- `NoSuchBucket`: check the exact bucket name and account context.
- Region/redirect errors: check the bucket's region and client configuration.
- Missing object: check the exact key, version, and whether a delete marker or
  lifecycle rule is involved.

Do not turn on public access to “make the test work.” Confirm the identity,
bucket, key, and required action instead.

## 5. SQS: asynchronous messaging

Amazon SQS is a managed message queue. Producers send messages; consumers
receive, process, and delete them. Receiving a message hides it temporarily
using a **visibility timeout**. If the consumer does not delete it before that
timeout expires, the message can become visible again. Standard queues provide
at-least-once delivery, so consumers should tolerate duplicate processing.

The Pulumi project creates a standard queue with SQS-managed encryption,
one-day retention, a 30-second visibility timeout, and 10-second long polling.
Use the [Pulumi guide](pulumi-guide.md) for the hands-on send/receive/delete
exercise. It explains how to preserve the receipt handle from the receive
operation and how to verify queue attributes.

Useful incident questions:

- Is the producer using the expected account, region, queue URL, and identity?
- Is the consumer polling the same queue?
- Is its visibility timeout long enough for normal processing time?
- Are messages being deleted after successful processing?
- Are failed messages repeatedly reappearing, or is a dead-letter queue
  configured and monitored?
- Are queue backlog and age-of-oldest-message increasing?

Never put credentials, secrets, or real customer data into a training message.
SQS requests and data transfer may be billable under current AWS pricing.

## 6. EC2 and load balancers: understand the request path

An EC2 instance is a virtual machine. Its behavior depends on an AMI, instance
type, attached storage, network interface, subnet, security groups, IAM
instance profile, and lifecycle state. An instance may continue to incur
charges while running; attached storage can have separate costs.

For this training, inspect only instances that an administrator has explicitly
identified as lab resources. Do not launch, stop, terminate, or change instances
as part of this read-only exercise.

```bash
aws ec2 describe-instances \
  --instance-ids <APPROVED_INSTANCE_ID> \
  --query 'Reservations[].Instances[].{Id:InstanceId,State:State.Name,Type:InstanceType,PrivateIP:PrivateIpAddress,PublicIP:PublicIpAddress,Subnet:SubnetId,SecurityGroups:SecurityGroups[].GroupId}' \
  --output table \
  --region "$AWS_REGION"
```

An Elastic Load Balancer (ELB) receives client traffic and routes it to
registered targets. For an Application Load Balancer (ALB), understand:

- Listener protocol and port (for example HTTPS/443).
- Listener rules and target groups.
- Target health checks and healthy/unhealthy state.
- Security-group paths from clients to the ALB and from the ALB to targets.
- TLS certificates and DNS records.

Typical fault isolation:

| Symptom | First checks |
|---|---|
| Hostname does not resolve | DNS record, hosted zone, resolver, expected endpoint |
| Connection times out | Route tables, NACLs, security groups, target address and port |
| TLS error | Listener certificate, hostname, certificate chain, client trust |
| ALB returns 5xx | Target health, target port, app logs, capacity, dependency health |
| Targets unhealthy | Health-check path/port, readiness, security-group path, app response |
| Instance reachable but app fails | Service process, bind address/port, host firewall, logs |

Use the Console or read-only `describe-*` commands to inspect approved lab
resources. Do not alter listeners, security groups, routes, or instances to
experiment in a shared account. Use a local Docker or Kubernetes lab for
hands-on network changes.

## 7. CloudWatch: logs, metrics, and alarms

CloudWatch collects and presents operational telemetry:

- **Logs:** timestamped events grouped into log groups and streams.
- **Metrics:** numeric time-series data, often with dimensions.
- **Alarms:** evaluate a metric over time and move between states such as
  `OK`, `ALARM`, and `INSUFFICIENT_DATA`.
- **Dashboards:** combine graphs and other widgets for a service view.

The Pulumi example creates `/training/orders-api` with seven-day retention. It
does not configure the application or a log agent to send events there. A log
group with no streams or events is expected until a producer is configured.
Log ingestion, storage, metric queries, and alarms can have costs.

Inspect approved training log groups and alarms:

```bash
aws logs describe-log-groups \
  --log-group-name-prefix /training/ \
  --query 'logGroups[].{Name:logGroupName,Retention:retentionInDays,StoredBytes:storedBytes}' \
  --output table \
  --region "$AWS_REGION"

aws cloudwatch describe-alarms \
  --query 'MetricAlarms[].{Name:AlarmName,State:StateValue,Metric:MetricName,Namespace:Namespace}' \
  --output table \
  --region "$AWS_REGION"
```

Use a narrow log-group filter and an approved time range when exploring logs.
Avoid copying sensitive event contents into tickets or chat. For the sample
application, its local Docker logs and Prometheus metrics are available without
AWS; use those for hands-on log/metric analysis.

When an alarm is firing:

1. Confirm the alarm name, state, evaluation period, threshold, and metric
   dimensions.
2. Check whether the metric has data and whether the alarm is
   `INSUFFICIENT_DATA`.
3. Correlate the time window with application logs, deployment events, and
   dependency health.
4. Separate the measured symptom from the suspected cause.
5. Verify recovery from the same metric or a customer-facing health check.

## 8. Connect the services to the order API

Draw a simple architecture for the sample:

```text
Client
  -> DNS / optional load balancer
  -> order API running locally or in Kubernetes
       -> IAM workload identity (in AWS, when configured)
       -> S3 for durable objects (not implemented by the in-memory API)
       -> SQS for asynchronous events (not wired into the API yet)
       -> CloudWatch for AWS logs/metrics (not wired into the API yet)
```

Clearly distinguish what the repository already does from an architecture
proposal. The local API stores orders in memory. The Pulumi example provisions
AWS resources, but does not add AWS authentication or connect the API to S3,
SQS, or CloudWatch.

Discuss:

1. Which identity runs Pulumi, and which identity should the application use?
2. Why should the application role have only the required bucket/object or
   queue actions?
3. Which network paths are required from a workload to AWS APIs?
4. What evidence would prove that an SQS consumer processed an event?
5. Which metrics or alarms would detect a growing queue backlog?
6. How would a deployment change be correlated with an application error?

## 9. Troubleshooting checklist

For any AWS operational problem, collect evidence in this order:

1. **Identity:** `aws sts get-caller-identity`.
2. **Account and region:** confirm profile, account ID, and region.
3. **Resource:** confirm exact ARN/name, region, and owning account.
4. **Permission:** identify the exact action and resource; investigate denies.
5. **Network:** DNS, route, security group/NACL, endpoint, port, TLS.
6. **Service state:** resource status, health checks, queue depth, or API state.
7. **Telemetry:** relevant logs, metrics, alarms, deployment time, request ID.
8. **Change safety:** propose the smallest reversible change and review it
   before applying.
9. **Verification:** test the original failing operation and a user-facing
   health signal.
10. **Cleanup:** confirm any temporary training resources and data are removed
    through their owner/IaC workflow.

Do not retry a failing deployment repeatedly, broaden permissions blindly, or
change multiple network layers at once. Preserve the first useful error and
record what changed.

## 10. Completion exercise

Complete this exercise without creating cloud resources:

- [ ] Verify and explain the AWS identity and approved training region.
- [ ] Draw an IAM role, trust policy, and least-privilege permission example.
- [ ] Trace a client-to-service path through DNS, load balancer, VPC routes,
  security groups, and an application target.
- [ ] Explain what the Pulumi S3 and SQS examples create and how to operate
  them safely.
- [ ] Describe EC2 and load-balancer health checks without modifying resources.
- [ ] Find the sample CloudWatch log group and explain why it might be empty.
- [ ] Write a short incident note with impact, evidence, hypothesis, next
  diagnostic step, and a verification signal.

## Next step

Use the [training labs](labs.md) to continue the wider operations sequence.
When AWS access is not available, practice the same IAM reasoning, network
tracing, log analysis, and health-check workflow with the local Kubernetes,
Docker, Prometheus, and Splunk labs.
