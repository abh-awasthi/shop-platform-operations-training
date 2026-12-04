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
}
