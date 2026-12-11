# Authentication and Authorization: Identities, Access, and RBAC

This guide explains how to identify a caller, decide what that caller may do,
and troubleshoot access failures across an application, Kubernetes, and AWS.
It uses the `orders-api` workload in this repository for a practical,
namespace-scoped Kubernetes RBAC lab.

> **Safety:** Use only a disposable local Kubernetes cluster for the hands-on
> lab. The API in this repository has no end-user authentication. Do not send
> real credentials or tokens, do not use production identities, and do not
> grant broad access to make an error disappear.

## Learning goals

After completing the guide, you should be able to:

- Explain authentication versus authorization.
- Distinguish a human identity, Kubernetes ServiceAccount, AWS IAM role, and
  application end-user identity.
- Read a Kubernetes Role and RoleBinding and predict access.
- Use `kubectl auth can-i` to test a specific action and resource.
- Diagnose `401`, `403`, and Kubernetes `Forbidden` responses.
- Propose a safe authentication design without adding credentials to this
  intentionally unauthenticated training API.

## 1. The core distinction

**Authentication (AuthN)** answers: “Who or what is making this request?”

**Authorization (AuthZ)** answers: “May this authenticated identity perform
this action on this resource?”

```text
Caller -> authenticate identity -> evaluate permissions -> allow or deny
```

An authenticated identity is not automatically authorized. Likewise, a
network connection or a valid token does not imply permission to every API or
resource.

Common HTTP patterns:

- `401 Unauthorized`: the HTTP request is missing valid authentication
  credentials, or the credentials are invalid or expired. Despite the word
  “Unauthorized,” this status usually indicates an authentication problem.
- `403 Forbidden`: the caller is understood but is not allowed to perform the
  requested action.
- `404 Not Found`: the requested route or resource is unavailable. Some
  systems intentionally return 404 rather than disclose that a protected
  resource exists.

These are conventions. Inspect the response body and the system's documented
behavior rather than assuming every service uses the same mapping.

## 2. Identity layers: keep them separate

One application operation can cross several security boundaries. Each layer
has its own identity and authorization system.

| Layer | Example identity | What it controls |
|---|---|---|
| Human/operator | SSO user or assumed cloud role | Who can access the cloud console, cluster, or deployment tools |
| Kubernetes API caller | User, group, or client identity from kubeconfig | Who can read or change Kubernetes API resources |
| Kubernetes workload identity | ServiceAccount assigned to a Pod | What the workload may do to the Kubernetes API, if it has a token and RBAC permissions |
| AWS workload identity | An IAM role obtained through an approved workload identity mechanism | What an application running on AWS can do to AWS services |
| Application end user | A customer account represented by an OIDC/OAuth token or session | Which application endpoints and records a person may access |

These are not interchangeable:

- A Kubernetes ServiceAccount is not an AWS IAM role.
- A Kubernetes Role does not protect an HTTP endpoint in the application.
- An AWS permission does not grant access to Kubernetes resources.
- A successful login does not mean every action in the application should be
  allowed.
- `kubectl auth can-i` tests Kubernetes API authorization, not application
  permissions or AWS IAM permissions.

## 3. Authorization concepts

### Kubernetes RBAC

Kubernetes Role-Based Access Control (RBAC) describes permissions with:

- **Role:** namespace-scoped permissions.
- **ClusterRole:** cluster-wide or reusable permission rules.
- **RoleBinding:** grants a Role or ClusterRole within one namespace.
- **ClusterRoleBinding:** grants a ClusterRole across the cluster.
- **Subject:** the user, group, or ServiceAccount receiving permissions.
- **Rule:** API groups, resources, resource names, and verbs.

Common Kubernetes verbs include `get`, `list`, `watch`, `create`, `update`,
`patch`, and `delete`. Prefer the smallest set of verbs and resources needed.
Avoid wildcard rules such as `resources: ["*"]` or `verbs: ["*"]` unless there
is a reviewed, exceptional requirement.

### AWS IAM

AWS IAM policies grant or deny AWS API actions for a principal and resources.
Roles are commonly assumed for people and workloads. Trust policies specify
who may assume a role; permission policies specify what the role may do.
Explicit denies, permission boundaries, session policies, resource policies,
and organization controls can also affect the final decision.

Use the [AWS Basics guide](aws-basics-guide.md) for AWS identity and
`AccessDenied` troubleshooting. Do not store long-lived access keys in a Pod,
container image, repository, or application configuration.

### Application authorization

An HTTP application needs its own authentication and authorization design.
For example, the application may authenticate a user through an approved
OpenID Connect (OIDC) identity provider, then check whether the user is allowed
to perform an operation on a particular order.

Authentication alone is not enough. An application must also enforce
authorization on every protected operation and resource. Never trust a user
ID supplied only in a request body or URL as proof that the caller owns that
record.

## 4. What this repository does and does not do

The order API in [`../app/main.py`](../app/main.py) has **no end-user
authentication or authorization**. Anyone who can reach the listener can call
its health, order, and metrics endpoints. It is an intentionally simplified
training server; do not expose it publicly or use it for real data.

The Kubernetes manifests use the `orders-api` ServiceAccount and include a
Role that permits `get` on only the `orders-api-config` ConfigMap in the
`training` namespace. The Deployment also sets
`automountServiceAccountToken: false`. The API does not call the Kubernetes
API, so it does not need a mounted Kubernetes API token. The Role and
RoleBinding exist as an RBAC teaching example and are not an application login
system.

Inspect the source manifests:

- [`../k8s/base/rbac.yaml`](../k8s/base/rbac.yaml): ServiceAccount, Role, and
  RoleBinding.
- [`../k8s/base/app.yaml`](../k8s/base/app.yaml): Deployment identity and
  token-mount setting.

## 5. Lab setup: use a local cluster

Run all Kubernetes commands from the repository root. Start your local cluster
first, then confirm the current context and node:

```bash
cd /path/to/Training
kubectl config current-context
kubectl get nodes
```

Proceed only if the context is the intended local cluster, such as kind,
minikube, or Docker Desktop Kubernetes. If the manifests are not deployed,
follow the setup in the [Kubernetes guide](kubernetes-helm-guide.md) or apply
them to the verified local context:

```bash
kubectl apply -f k8s/base/namespace.yaml
kubectl apply -f k8s/base/rbac.yaml -f k8s/base/app.yaml
```

Confirm the lab namespace and RBAC objects exist:

```bash
kubectl get namespace training
kubectl get serviceaccount,role,rolebinding -n training
kubectl get deployment orders-api -n training
```

Applying manifests changes the selected cluster. Do not run these commands
against a production or shared context.

## 6. Lab 1: inspect the workload identity

Read the relevant fields from the API server:

```bash
kubectl get serviceaccount orders-api -n training \
  -o jsonpath='{.automountServiceAccountToken}{"\n"}'
kubectl get deployment orders-api -n training \
  -o jsonpath='{.spec.template.spec.serviceAccountName}{"\n"}'
```

Expected:

- The ServiceAccount query prints `false`.
- The Deployment query prints `orders-api`.

Discuss:

1. What identity does the Pod use if it needs to call the Kubernetes API?
2. Why should a workload that does not call the Kubernetes API avoid an
   automatically mounted API token?
3. Does this ServiceAccount automatically have AWS permissions?
4. Does this ServiceAccount authenticate customers to the HTTP API?

The answer to the last two questions is **no**. Cloud workload identity and
end-user authentication must be configured separately.

## 7. Lab 2: test exact RBAC permissions

The Role in `rbac.yaml` allows the ServiceAccount to `get` only the named
`orders-api-config` ConfigMap. It does not allow listing ConfigMaps, reading a
different named ConfigMap, or getting Pods.

If your current Kubernetes identity is allowed to impersonate ServiceAccounts,
test the rules with `kubectl auth can-i`:

```bash
kubectl auth can-i get configmaps \
  --resource-name=orders-api-config \
  --as=system:serviceaccount:training:orders-api \
  -n training

kubectl auth can-i get configmaps \
  --resource-name=another-config \
  --as=system:serviceaccount:training:orders-api \
  -n training

kubectl auth can-i list configmaps \
  --as=system:serviceaccount:training:orders-api \
  -n training

kubectl auth can-i get pods \
  --as=system:serviceaccount:training:orders-api \
  -n training
```

Expected results, in order: `yes`, `no`, `no`, `no`.

`--as` asks the API server to impersonate the ServiceAccount. The human or
client identity running the command must itself be allowed to impersonate that
subject. If the command returns an impersonation `Forbidden` error, that does
not prove the ServiceAccount's permissions. Do not switch to a cluster-admin
credential to bypass the restriction. Ask the local cluster administrator to
run the check, or test what your current identity can do:

```bash
kubectl auth can-i --list -n training
kubectl auth can-i get configmaps \
  --resource-name=orders-api-config \
  -n training
```

When checking a Role with `resourceNames`, include the specific resource name.
An unrestricted `list` request does not name one object and should not be
granted by this Role.

## 8. Lab 3: observe a narrow permission change

This exercise temporarily grants the `orders-api` ServiceAccount permission to
**list ConfigMaps only in the local `training` namespace**. It does not grant
access to Secrets, other namespaces, or cluster-wide resources. Do not run it
outside a disposable local cluster. Your current operator identity must already
be authorized to create and delete Roles and RoleBindings in this namespace.
If it is not, skip this mutating exercise rather than requesting broad or
cluster-wide permissions.

First, verify the context and confirm the current result is `no`:

```bash
kubectl config current-context
kubectl auth can-i list configmaps \
  --as=system:serviceaccount:training:orders-api \
  -n training
```

Create a temporary Role and RoleBinding:

```bash
cat > /tmp/authz-lab-list-configmaps.yaml <<'YAML'
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: authz-lab-list-configmaps
  namespace: training
rules:
  - apiGroups: [""]
    resources: ["configmaps"]
    verbs: ["list"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: authz-lab-list-configmaps
  namespace: training
subjects:
  - kind: ServiceAccount
    name: orders-api
    namespace: training
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: Role
  name: authz-lab-list-configmaps
YAML

kubectl apply -f /tmp/authz-lab-list-configmaps.yaml
```

Check the result:

```bash
kubectl auth can-i list configmaps \
  --as=system:serviceaccount:training:orders-api \
  -n training

kubectl auth can-i get secrets \
  --as=system:serviceaccount:training:orders-api \
  -n training
```

Expected: ConfigMap listing is now `yes`; Secret access remains `no`. The
RoleBinding is namespace-scoped, but listing ConfigMaps could reveal
configuration values in that namespace. Treat that as a sensitive permission,
even though this lab does not grant it for long.

### Required cleanup

Remove the temporary Role and RoleBinding immediately, then confirm list access
returns to `no`:

```bash
kubectl delete -f /tmp/authz-lab-list-configmaps.yaml
kubectl auth can-i list configmaps \
  --as=system:serviceaccount:training:orders-api \
  -n training
kubectl get role,rolebinding -n training
```

Expected: the temporary RBAC objects are gone and the original narrow
permissions are restored. If `kubectl delete` fails, stop and resolve cleanup
before continuing. Remove the temporary manifest after confirming the objects
are gone:

```bash
rm /tmp/authz-lab-list-configmaps.yaml
```

## 9. Lab 4: distinguish Kubernetes RBAC from application access

Check the application endpoints on the local cluster. If the Deployment is
ready, open a port-forward in one terminal:

```bash
kubectl -n training port-forward service/orders-api 8080:80
```

In another terminal:

```bash
curl -i http://127.0.0.1:8080/healthz
curl -i http://127.0.0.1:8080/orders
```

The API currently has no end-user authentication. The HTTP responses do not
depend on the `orders-api` Kubernetes Role because these requests go to the
application over HTTP; the Role controls calls made to the Kubernetes API.
This illustrates why Kubernetes RBAC is not a substitute for application
authentication.

Stop the port-forward with Ctrl+C. Do not add a fake hard-coded password or
bearer token as an exercise. The next section is a design exercise, not a
request to deploy an incomplete authentication feature.

## 10. Design exercise: protect an application endpoint

Propose a safe design for protecting `POST /orders` without implementing it in
this training API:

1. **Identity provider:** choose an approved OIDC provider. Describe the
   authorization-code flow with PKCE for a browser or mobile public client.
2. **Token validation:** identify the trusted issuer, audience, signature
   verification keys, expiry, and required claims. Never trust a decoded token
   until its signature and claims have been validated.
3. **Authentication boundary:** decide whether the API validates access tokens
   itself or trusts a gateway that validates them and passes identity through
   a protected, authenticated channel.
4. **Authorization rules:** define which authenticated users can create,
   list, or access an order. Enforce ownership checks server-side for each
   order ID.
5. **Failure behavior:** decide what unauthenticated requests receive (`401`)
   and what authenticated but unauthorized requests receive (`403`), without
   revealing sensitive resource details.
6. **Token handling:** do not log bearer tokens; use TLS; keep browser tokens
   out of insecure storage; define expiry, refresh, revocation, and logout
   behavior.
7. **Operations:** define audit events that record the actor, action, result,
   and safe request ID without recording credentials or unnecessary personal
   data.
8. **Tests:** cover missing token, invalid signature, wrong issuer/audience,
   expired token, valid user, forbidden action, and access to another user's
   order.

For any real application, use established identity libraries and provider
metadata rather than hand-writing JWT cryptography. Have the design reviewed
for the application's threat model and data sensitivity.

## 11. Troubleshooting authorization failures

Collect exact evidence before changing policy:

1. Identify the caller: human, Kubernetes API client, workload, AWS role, or
   application user?
2. Identify the resource and action: which object and which verb/API operation?
3. Verify context, namespace, account, and region as applicable.
4. Confirm the request was authenticated as the expected principal.
5. Inspect the applicable Role/RoleBinding or IAM/resource policies.
6. Check for explicit denies, scope mismatches, and required conditions.
7. Use `can-i` or the service's supported policy simulation to test one
   permission at a time.
8. Apply the smallest reviewed change, then repeat the exact failing request.
9. Remove temporary lab access and verify the original policy state.

Do not solve a `Forbidden` error by granting `cluster-admin`,
`AdministratorAccess`, wildcard resources, or wildcard verbs.

## Completion checklist

- [ ] Explain authentication versus authorization in your own words.
- [ ] Identify the human, Kubernetes workload, AWS workload, and application
  user identities in a request path.
- [ ] Explain why `orders-api` has no automatically mounted API token.
- [ ] Predict and verify the ServiceAccount's exact `can-i` results.
- [ ] Add and remove the temporary namespace-scoped lab permission.
- [ ] Explain why the app's HTTP routes are still unauthenticated.
- [ ] Propose application authentication and authorization tests without
  placing credentials in source code or logs.

Continue with the [Kubernetes debugging guide](kubernetes-debugging-guide.md)
and [AWS Basics guide](aws-basics-guide.md) to practice authorization
troubleshooting in their respective layers.
