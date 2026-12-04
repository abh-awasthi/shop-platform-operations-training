# Jsonnet and libsonnet for Kubernetes Configuration

This guide introduces Jsonnet using the sample `orders-api` configuration in
[`../jsonnet/`](../jsonnet/). It covers evaluation, imports, shared values,
functions, overrides, and reviewing generated Kubernetes resources.

Jsonnet is a data templating language. It evaluates expressions and emits JSON;
Kubernetes accepts JSON manifests as well as YAML. A `.libsonnet` file is a
Jsonnet library by convention, not a different language or a compiled format.

> **Render and review before applying.** The examples generate Kubernetes
> resources for the `training` namespace and use the same resource names as
> the base manifests. Avoid applying alternate generated manifests to a
> namespace already managed by another source until you have reviewed all
> differences.

## 1. Install and check Jsonnet

On macOS with Homebrew:

```bash
brew install jsonnet
jsonnet --version
```

On other operating systems, install the Jsonnet command-line tool using the
package manager or release method approved for that machine. You need the
`jsonnet` executable on your `PATH`.

Run commands below from the project root:

```bash
cd /path/to/Training
jsonnet --version
```

## 2. Explore the sample files

Read both files:

- [`../jsonnet/orders.libsonnet`](../jsonnet/orders.libsonnet) defines shared
  application values: name, namespace, image, port, replica count, and
  resources.
- [`../jsonnet/deployment.libsonnet`](../jsonnet/deployment.libsonnet)
  imports those values and builds a Namespace, Deployment, and Service.

The import is explicit:

```jsonnet
local app = import 'orders.libsonnet';
```

Because `deployment.libsonnet` imports a sibling file, evaluate the entry
point from its directory or use the path from the project root:

```bash
jsonnet jsonnet/deployment.libsonnet
```

The result is a JSON object with `namespace`, `deployment`, and `service`
properties. It is a useful evaluation result, but Kubernetes expects a
resource or a Kubernetes `List`, not this named wrapper object.

## 3. Render a Kubernetes List

Wrap the generated resources in a Kubernetes `List` so the result can be
reviewed with standard Kubernetes tools:

```bash
jsonnet -e \
  '{apiVersion: "v1", kind: "List", items: std.objectValues(import "jsonnet/deployment.libsonnet")}' \
  > /tmp/orders-jsonnet-list.json
```

Inspect the generated resource kinds, names, and key settings:

```bash
python3 -m json.tool /tmp/orders-jsonnet-list.json
```

If `kubectl` is available, compare the rendered objects with the current
cluster before making changes:

```bash
kubectl diff -f /tmp/orders-jsonnet-list.json
```

`kubectl diff` can exit non-zero when it finds differences; inspect the
displayed diff rather than treating that status alone as a render failure.
Do not apply this sample output to a shared or production cluster. The
generated Deployment is intentionally smaller than the full Kubernetes
manifest and does not include every security and service-account setting in
[`../k8s/base/app.yaml`](../k8s/base/app.yaml).

## 4. Trace shared values into resources

Inspect the generated Deployment and Service:

```bash
grep -nE '"(name|namespace|image|replicas|containerPort|memory|cpu)"' \
  /tmp/orders-jsonnet-list.json
```

Trace these values from `orders.libsonnet` to `deployment.libsonnet`:

| Shared value | Generated field |
|---|---|
| `app.name` | Deployment, Service, container, and selector names/labels |
| `app.namespace` | Namespace resource and namespaced resource metadata |
| `app.image` | Deployment container image |
| `app.port` | Container port and `PORT` environment variable |
| `app.replicas` | Deployment replica count |
| `app.resources` | Container requests and limits |

This separation is the core reuse pattern: change a value in one place, then
evaluate the entry point to see all resources that depend on it.

## 5. Change a shared value

Use a scratch copy so the starter configuration remains unchanged:

```bash
mkdir -p /tmp/orders-jsonnet-lab
cp jsonnet/*.libsonnet /tmp/orders-jsonnet-lab/
cd /tmp/orders-jsonnet-lab
```

Edit `orders.libsonnet` and change `replicas` from `1` to `2`. Evaluate it:

```bash
jsonnet -e \
  '{apiVersion: "v1", kind: "List", items: std.objectValues(import "deployment.libsonnet")}' \
  > /tmp/orders-jsonnet-two-replicas.json
```

Inspect `spec.replicas` in the output and explain why it changed. Repeat with
the image or container port. Confirm the value appears in every resource field
that should use it; avoid blind text replacement in the rendered output.

Return to the project root when finished:

```bash
cd /path/to/Training
```

## 6. Learn object composition and functions

Jsonnet objects can be extended with `+`. For example, an environment-specific
override can build on a shared object without duplicating every field:

```jsonnet
local base = {
  name: 'orders-api',
  replicas: 1,
  resources: { requests: { cpu: '50m' } },
};

base + {
  replicas: 3,
  resources+: {
    limits: { memory: '128Mi' },
  },
}
```

`resources+:` extends the nested `resources` object; a plain `resources:`
would replace that field. Use composition deliberately and inspect the final
evaluated object to catch accidental replacement.

Functions are values and can generate repeated structures:

```jsonnet
local appContainer(name, image, port) = {
  name: name,
  image: image,
  ports: [{ containerPort: port }],
};

appContainer('orders-api', 'shop-orders-api:training', 8080)
```

These are standalone examples for experimentation. The current project
library uses imported shared values and object construction; it does not yet
use parameterized functions or environment overlays.

### Optional scratch exercise: make the library function-based

Continue in the scratch copy:

```bash
cd /tmp/orders-jsonnet-lab
```

Turn the top-level object in `orders.libsonnet` into a function with an
optional parameter:

```jsonnet
function(overrides={})
  {
    name: 'orders-api',
    namespace: 'training',
    image: 'shop-orders-api:training',
    port: 8080,
    replicas: 1,
    resources: {
      requests: { cpu: '50m', memory: '64Mi' },
      limits: { cpu: '250m', memory: '128Mi' },
    },
  } + overrides
```

Then update the import in `deployment.libsonnet` to call it:

```jsonnet
local app = import 'orders.libsonnet'();
```

Test a different replica count from a separate expression:

```bash
jsonnet -e \
  '(import "orders.libsonnet")({replicas: 2}).replicas'
```

For this function-based version, also update the import and call in the
entry point itself calls the library function. From the scratch directory,
render the updated resources:

```bash
jsonnet -e \
  '{apiVersion: "v1", kind: "List", items: std.objectValues(import "deployment.libsonnet")}' \
  > /tmp/orders-jsonnet-function-list.json
```

Compare the result with the unmodified starter files.

## 7. Validate and review changes

Before using generated configuration:

1. Evaluate the intended entry point and confirm Jsonnet exits successfully.
2. Inspect the complete rendered output, not just the edited source value.
3. Check Kubernetes resource kinds, names, namespaces, selectors, ports,
   probes, and resource limits.
4. Compare the output with the manifests or Helm chart that currently own the
   cluster objects.
5. Use `kubectl diff` against a disposable cluster before applying.
6. If applying in a lab, verify rollout status, ready Pods, Service endpoints,
   and a real request; have a rollback path.

The sample output does not include all fields from the base Kubernetes
manifests, including the ServiceAccount and container security settings. A
rendered object can be valid JSON and still be incomplete or unsafe for a
target environment.

## 8. Common issues

| Symptom | Check |
|---|---|
| `jsonnet: command not found` | Install the CLI and confirm it is on `PATH`. |
| Import cannot be found | Run from the project root with the shown path, or check the import path relative to the importing file. |
| JSON parses but `kubectl` rejects it | Ensure the output is a Kubernetes resource or a `kind: List`, not the named wrapper object. |
| A changed value is absent | Trace the field through the imported object and entry point; confirm the edited file is the one being imported. |
| A nested setting disappeared | Check whether object composition replaced a field; use `field+:` when extending a nested object. |
| Unexpected cluster diff | Compare the generated manifest with the resource's current owner and review omitted fields before applying. |

## 9. Completion checklist

- I can explain what Jsonnet evaluates and why `.libsonnet` is a naming
  convention.
- I can trace an imported value to its generated Kubernetes fields.
- I can render the named resource bundle as a Kubernetes `List`.
- I can explain the difference between replacing an object field and extending
  it with `+:`.
- I can review generated output and identify omissions before applying it.

## Next topic

Continue with **Pulumi**: stacks, configuration and secrets, state management,
previewing infrastructure changes, and safely deploying to a disposable AWS
account. Review the project limitations and AWS prerequisites before running
any infrastructure command.
