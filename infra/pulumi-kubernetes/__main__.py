import pulumi
import pulumi_kubernetes as kubernetes

config = pulumi.Config()
app_ready = config.get("appReady") or "true"

provider = kubernetes.Provider(
    "docker-desktop",
    context="docker-desktop",
)

namespace = kubernetes.core.v1.Namespace(
    "training",
    metadata=kubernetes.meta.v1.ObjectMetaArgs(name="training"),
    opts=pulumi.ResourceOptions(provider=provider),
)

service_account = kubernetes.core.v1.ServiceAccount(
    "orders-api",
    metadata=kubernetes.meta.v1.ObjectMetaArgs(
        name="orders-api",
        namespace="training",
    ),
    automount_service_account_token=False,
    opts=pulumi.ResourceOptions(provider=provider, depends_on=[namespace]),
)

config_map = kubernetes.core.v1.ConfigMap(
    "orders-api-config",
    metadata=kubernetes.meta.v1.ObjectMetaArgs(
        name="orders-api-config",
        namespace="training",
    ),
    data={"PORT": "8080", "APP_READY": app_ready},
    opts=pulumi.ResourceOptions(provider=provider, depends_on=[namespace]),
)

role = kubernetes.rbac.v1.Role(
    "orders-api-read-config",
    metadata=kubernetes.meta.v1.ObjectMetaArgs(
        name="orders-api-read-config",
        namespace="training",
    ),
    rules=[kubernetes.rbac.v1.PolicyRuleArgs(
        api_groups=[""],
        resources=["configmaps"],
        resource_names=["orders-api-config"],
        verbs=["get"],
    )],
    opts=pulumi.ResourceOptions(provider=provider, depends_on=[namespace]),
)

role_binding = kubernetes.rbac.v1.RoleBinding(
    "orders-api-read-config-binding",
    metadata=kubernetes.meta.v1.ObjectMetaArgs(
        name="orders-api-read-config",
        namespace="training",
    ),
    subjects=[kubernetes.rbac.v1.SubjectArgs(
        kind="ServiceAccount",
        name="orders-api",
        namespace="training",
    )],
    role_ref=kubernetes.rbac.v1.RoleRefArgs(
        api_group="rbac.authorization.k8s.io",
        kind="Role",
        name="orders-api-read-config",
    ),
    opts=pulumi.ResourceOptions(provider=provider, depends_on=[service_account, role]),
)

deployment = kubernetes.apps.v1.Deployment(
    "orders-api",
    metadata=kubernetes.meta.v1.ObjectMetaArgs(
        name="orders-api",
        namespace="training",
    ),
    spec=kubernetes.apps.v1.DeploymentSpecArgs(
        replicas=1,
        selector=kubernetes.meta.v1.LabelSelectorArgs(
            match_labels={"app": "orders-api"},
        ),
        template=kubernetes.core.v1.PodTemplateSpecArgs(
            metadata=kubernetes.meta.v1.ObjectMetaArgs(
                labels={"app": "orders-api"},
            ),
            spec=kubernetes.core.v1.PodSpecArgs(
                service_account_name="orders-api",
                containers=[kubernetes.core.v1.ContainerArgs(
                    name="orders-api",
                    image="shop-orders-api:training",
                    image_pull_policy="IfNotPresent",
                    ports=[kubernetes.core.v1.ContainerPortArgs(
                        name="http",
                        container_port=8080,
                    )],
                    env=[kubernetes.core.v1.EnvVarArgs(
                        name="PORT",
                        value="8080",
                    )],
                    env_from=[kubernetes.core.v1.EnvFromSourceArgs(
                        config_map_ref=kubernetes.core.v1.ConfigMapEnvSourceArgs(
                            name="orders-api-config",
                        ),
                    )],
                    resources=kubernetes.core.v1.ResourceRequirementsArgs(
                        requests={"cpu": "50m", "memory": "64Mi"},
                        limits={"cpu": "250m", "memory": "128Mi"},
                    ),
                    liveness_probe=kubernetes.core.v1.ProbeArgs(
                        http_get=kubernetes.core.v1.HTTPGetActionArgs(
                            path="/healthz",
                            port="http",
                        ),
                        initial_delay_seconds=2,
                        period_seconds=10,
                    ),
                    readiness_probe=kubernetes.core.v1.ProbeArgs(
                        http_get=kubernetes.core.v1.HTTPGetActionArgs(
                            path="/readyz",
                            port="http",
                        ),
                        period_seconds=5,
                    ),
                )],
            ),
        ),
    ),
    opts=pulumi.ResourceOptions(
        provider=provider,
        depends_on=[namespace, service_account, config_map],
    ),
)

service = kubernetes.core.v1.Service(
    "orders-api",
    metadata=kubernetes.meta.v1.ObjectMetaArgs(
        name="orders-api",
        namespace="training",
        labels={"app": "orders-api"},
    ),
    spec=kubernetes.core.v1.ServiceSpecArgs(
        type="ClusterIP",
        selector={"app": "orders-api"},
        ports=[kubernetes.core.v1.ServicePortArgs(
            name="http",
            port=80,
            target_port="http",
        )],
    ),
    opts=pulumi.ResourceOptions(provider=provider, depends_on=[deployment]),
)

pulumi.export("namespace", "training")
pulumi.export("deployment", deployment.metadata.name)
pulumi.export("service", service.metadata.name)
