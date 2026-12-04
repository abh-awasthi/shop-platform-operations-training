import pulumi
import pulumi_docker as docker

network = docker.Network(
    "training-network",
    name="pulumi-training",
)

image = docker.Image(
    "orders-api-image",
    image_name="pulumi-shop-orders-api:training",
    build=docker.DockerBuildArgs(
        context="../..",
        dockerfile="Dockerfile",
    ),
)

container = docker.Container(
    "orders-api",
    name="pulumi-orders-api",
    image=image.image_name,
    restart="unless-stopped",
    envs=[
        "PORT=8080",
        "APP_READY=true",
    ],
    ports=[
        docker.ContainerPortArgs(
            internal=8080,
            external=8080,
        )
    ],
    networks_advanced=[
        docker.ContainerNetworksAdvancedArgs(
            name=network.name,
        )
    ],
)

pulumi.export("container_name", container.name)
pulumi.export("container_id", container.id)
pulumi.export("orders_api_url", "http://localhost:8080")
