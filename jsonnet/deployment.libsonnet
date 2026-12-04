local app = import 'orders.libsonnet';

{
  namespace: {
    apiVersion: 'v1',
    kind: 'Namespace',
    metadata: { name: app.namespace },
  },
  deployment: {
    apiVersion: 'apps/v1',
    kind: 'Deployment',
    metadata: { name: app.name, namespace: app.namespace },
    spec: {
      replicas: app.replicas,
      selector: { matchLabels: { app: app.name } },
      template: {
        metadata: { labels: { app: app.name } },
        spec: {
          containers: [{
            name: app.name,
            image: app.image,
            ports: [{ name: 'http', containerPort: app.port }],
            env: [{ name: 'PORT', value: std.toString(app.port) }],
            readinessProbe: {
              httpGet: { path: '/readyz', port: 'http' },
              periodSeconds: 5,
            },
            livenessProbe: {
              httpGet: { path: '/healthz', port: 'http' },
              periodSeconds: 10,
            },
            resources: app.resources,
          }],
        },
      },
    },
  },
  service: {
    apiVersion: 'v1',
    kind: 'Service',
    metadata: { name: app.name, namespace: app.namespace },
    spec: {
      type: 'ClusterIP',
      selector: { app: app.name },
      ports: [{ name: 'http', port: 80, targetPort: 'http' }],
    },
  },
}
