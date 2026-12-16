# Networking: DNS, TCP, HTTP, TLS, Ports, and Load Balancing

This guide introduces the network path taken by a request and gives you
hands-on steps to trace it through the local Shop Platform training project.
The labs use only services in this repository and your own loopback interface.
No cloud account, public scan, or changes to your machine's network settings
are required.

> **Training environment only:** the sample API, Prometheus, and Grafana are
> not production-hardened. Keep them local; do not expose them to the public
> internet or use real customer data.

## What you will learn

- How DNS names become IP addresses and why container DNS differs from host DNS.
- How TCP connections use source and destination IP addresses and ports.
- How HTTP methods, paths, status codes, and headers travel over TCP.
- What TLS protects and how HTTPS differs from plain HTTP.
- How a published port and a container's listening port relate.
- How to isolate a failure by checking one network layer at a time.
- What a service load balancer does and how to inspect its backends.

## 1. Networking request path in one picture

For a browser request to the local API:

```text
curl / browser
    |
    | http://localhost:8080/healthz
    v
host loopback + TCP port 8080
    |
    | Docker published-port forwarding
    v
orders-api container :8080
    |
    v
HTTP handler returns status and body
```

For Prometheus scraping the API from inside Docker:

```text
Prometheus container
    | DNS lookup: orders-api -> container address
    | TCP connection to orders-api:8080
    | HTTP GET /metrics
    v
orders-api container
```

These are related but distinct checks:

1. **DNS:** can the client resolve the service name?
2. **IP routing:** is there a path to the resolved address?
3. **TCP:** can the client connect to the destination port?
4. **TLS (when used):** can the peers negotiate encryption and validate the
   server identity?
5. **HTTP:** does the server understand the method and path, and what status
   does it return?
6. **Application:** is the result healthy and correct for the requested work?

A successful check at one layer does not prove the next layer is healthy.
For example, a TCP connection can succeed while the HTTP route returns 404.

## 2. Core terms

| Term | Meaning | Example in this lab |
|---|---|---|
| IP address | Network-layer address of an interface | `127.0.0.1` is host loopback |
| DNS | Maps a name to an address | Compose resolves `orders-api` for peer containers |
| TCP | Reliable, ordered transport connection | Client connects to API port 8080 |
| Port | Identifies a transport endpoint on a host/address | Host `8080` forwards to container `8080` |
| HTTP | Request/response protocol carried here over TCP | `GET /healthz` returns `200` |
| TLS | Encrypts transport and authenticates a server certificate | HTTPS is HTTP carried over TLS |
| Load balancer | Distributes connections or requests across backends | Kubernetes Service selects matching Pods |

`localhost` and `127.0.0.1` always refer to the current network namespace.
Inside a container, `localhost` means that container, not your laptop and not
another container. Containers on the same Compose network should use Compose
service names such as `orders-api`, `prometheus`, or `java-metrics`.

## 3. Prerequisites and start the local lab

You need:

- Docker Desktop or a local Docker Engine.
- Docker Compose v2 (`docker compose`).
- `curl` and Python 3 for the host-side checks. `curl` is available on current
  macOS, Linux, and Windows installations; Windows PowerShell may also use
  `curl.exe` explicitly.

From the repository root:

```bash
docker info
docker compose version
docker compose up --build -d
docker compose ps
```

Wait for the API health check to become healthy. The relevant local endpoints
are:

| Service | Host URL / port | Container port |
|---|---|---:|
| Orders API | `http://localhost:8080` | 8080 |
| Java metrics demo | `http://localhost:8081` | 8081 |
| Prometheus | `http://localhost:9090` | 9090 |
| Grafana | `http://localhost:3000` | 3000 |

The Java demo, Prometheus, and Grafana host ports are bound to loopback where
configured. The orders API and Prometheus Compose mappings use the current
project defaults; keep the lab on a trusted local machine.

Check application health and see the HTTP response:

```bash
curl -i http://localhost:8080/healthz
curl -i http://localhost:8080/readyz
```

Expect an HTTP `200` response from both endpoints. The response headers show
the HTTP status and metadata; the response body follows the blank line.

## 4. Lab A — inspect names and addresses

### Host loopback

The host can resolve `localhost` without a public DNS lookup:

```bash
python3 -c 'import socket; print(socket.getaddrinfo("localhost", 8080, type=socket.SOCK_STREAM))'
```

On Windows, use `py` in place of `python3` if that is how Python is installed.
Loopback addresses commonly include `127.0.0.1` for IPv4 and `::1` for IPv6.

Inspect the machine's configured DNS resolvers if needed:

- macOS: `scutil --dns`
- Linux with systemd: `resolvectl status`
- Windows: `ipconfig /all`

These commands show local resolver configuration; they do not prove that a
particular application name resolves in a container.

### Compose service DNS

The Compose network has its own DNS names. Test them from the `orders-api`
container, which shares the network with the Java demo and Prometheus:

```bash
docker compose exec -T orders-api python -c 'import socket; names=("java-metrics","prometheus","grafana"); [print(name, sorted({entry[4][0] for entry in socket.getaddrinfo(name, None)})) for name in names]'
```

Each name should resolve to one or more container addresses. Those addresses
may change when containers are recreated; use the service name rather than
hard-coding an address.

Compare that with a host lookup:

```bash
python3 -c 'import socket; socket.getaddrinfo("java-metrics", 8081)'
```

The host normally cannot resolve `java-metrics`, because that name is provided
by Compose DNS inside the Docker network. A host should reach the demo through
its published port: `localhost:8081`.

**Takeaway:** use `localhost:published-port` from the host, and
`service-name:container-port` from a peer container.

## 5. Lab B — test TCP reachability and ports

Try a TCP connection from the API container to the Java container:

```bash
docker compose exec -T orders-api python -c 'import socket; s=socket.create_connection(("java-metrics",8081),timeout=3); print("connected:",s.getpeername()); s.close()'
```

This verifies name resolution and a TCP connection to Java port 8081. It does
not verify that an HTTP route works; test that in the next lab.

Test a host-published port with `curl`:

```bash
curl -v --connect-timeout 3 http://127.0.0.1:8081/healthz
```

For a TCP-only check, use one of these if installed:

```bash
nc -vz 127.0.0.1 8081
```

On macOS, inspect local listening ports with:

```bash
lsof -nP -iTCP:8080 -iTCP:8081 -iTCP:9090 -iTCP:3000 -sTCP:LISTEN
```

On Linux, use `ss -lntp`. On Windows PowerShell, use:

```powershell
Get-NetTCPConnection -State Listen |
  Where-Object { $_.LocalPort -in 8080,8081,9090,3000 }
```

The host's process/listener view may show Docker Desktop's forwarding process,
not the process inside the container.

### Interpret common connection errors

- **Connection refused:** the address was reachable, but no process accepted
  the connection on that port, or a firewall actively rejected it.
- **Connection timed out:** packets may be dropped, routed incorrectly, or
  blocked by a firewall; a timeout alone does not identify which.
- **Name or service not known:** DNS lookup failed before a connection could
  be made.
- **Connection succeeds but HTTP is wrong:** TCP worked; continue at the HTTP
  or application layer.

## 6. Lab C — inspect HTTP requests and responses

Use verbose curl output to inspect connection setup, request headers, response
status, and response headers:

```bash
curl -v http://localhost:8080/healthz
```

Ask for a path that does not exist:

```bash
curl -i http://localhost:8080/not-a-real-route
```

The server should return an HTTP error response. The important diagnostic
distinction is that a returned `404` proves the TCP and HTTP connection
reached a server; it is not the same failure as a connection timeout.

Create a valid order and inspect the response:

```bash
curl -i -X POST http://localhost:8080/orders \
  -H 'Content-Type: application/json' \
  -d '{"customer":"Ada","item":"book","quantity":2}'
```

Now send invalid JSON data that fails validation:

```bash
curl -i -X POST http://localhost:8080/orders \
  -H 'Content-Type: application/json' \
  -d '{"customer":"Ada","item":"book","quantity":true}'
```

The first request should return `201`; the invalid request should return `400`.
Both responses mean the network path worked and the API produced an
application-level result.

Use the following checklist when investigating an HTTP issue:

1. Is the URL scheme `http` or `https` as intended?
2. Is the hostname resolvable from the client's network?
3. Is the destination port correct and reachable?
4. Did the server return an HTTP status? Which one?
5. Is the method and path supported?
6. Do headers and body match the API contract?

## 7. Lab D — understand TLS and HTTPS

HTTP in the local API lab is plain text and does not provide encryption or
server identity validation. HTTPS wraps HTTP in TLS. TLS negotiates encryption
and checks that the certificate is valid for the hostname and trusted by the
client.

This repository does not run a local TLS terminator. Do not treat
`https://localhost:8080` as a valid test; the API port speaks plain HTTP, so a
TLS handshake should fail. A safe optional check against a known public
website, if your network allows outbound HTTPS, is:

```bash
curl -Iv --connect-timeout 5 https://example.com/
```

This makes one normal HTTPS request to `example.com`; it is not a scan. Review
the certificate subject/issuer and the negotiated TLS details printed by
curl. Corporate proxies, VPNs, or network policy may change what you see.

In production, TLS may terminate at a load balancer, ingress, reverse proxy, or
the application itself. Document where encryption starts and ends, whether
traffic is re-encrypted to the backend, how certificates are renewed, and
which component validates the certificate. Never disable certificate
verification as a general troubleshooting fix.

## 8. Lab E — map ports and Docker networking

Read the `ports` and `networks` sections in [`../compose.yaml`](../compose.yaml).
For example, the Java demo publishes host port 8081 to container port 8081,
while Grafana is explicitly bound to host loopback port 3000.

Ask Compose for the effective host mapping:

```bash
docker compose port orders-api 8080
docker compose port java-metrics 8081
docker compose port grafana 3000
```

Inspect the Compose network:

```bash
docker network ls
```

Compose gives the network a project-prefixed name (commonly
`training_training`). Copy the exact name from `docker network ls`, then inspect
it with `docker network inspect <network-name>`. Container IP addresses are
implementation details; service names are the stable client interface.

### Host versus container path exercise

Compare the two working paths:

```bash
# From the host:
curl -i http://localhost:8081/healthz

# From a peer container:
docker compose exec -T orders-api python -c 'from urllib.request import urlopen; print(urlopen("http://java-metrics:8081/healthz",timeout=3).read().decode())'
```

The first uses Docker's published host port. The second uses Compose DNS and
the container port directly. A container does not need the peer's host
published port for this second path.

## 9. Lab F — follow a failure one layer at a time

The following exercise stops only the Java demo container in this Compose
project. Prometheus, Grafana, and the API remain running.

1. Confirm baseline success:

   ```bash
   curl -i http://localhost:8081/healthz
   docker compose exec -T orders-api python -c 'import socket; socket.create_connection(("java-metrics",8081),timeout=3).close(); print("TCP connected")'
   ```

2. Stop Java:

   ```bash
   docker compose stop java-metrics
   ```

3. Retry the host request and peer TCP check. They should fail because the
   service is stopped. Inspect Prometheus at
   [Targets](http://localhost:9090/targets); the Java target should become
   **DOWN** after a scrape attempt.
4. Restore the service:

   ```bash
   docker compose start java-metrics
   docker compose ps
   ```

5. Wait for the health check and next Prometheus scrape, then verify the host
   request works and the target returns to **UP**.

Capture evidence before changing anything: exact command, error/status,
timestamp, service state, target state, and recovery result. Avoid restarting
all services when only one is under test.

## 10. Load balancing: concepts and Kubernetes view

A load balancer provides a stable frontend and sends connections or requests
to one of several healthy backends. Depending on the implementation, it may
operate at:

- **Layer 4:** chooses a backend using transport information such as IP and
  TCP/UDP port.
- **Layer 7:** understands application protocols such as HTTP and can route
  based on hostnames, paths, headers, or other request properties.

Load balancing does not automatically make an app highly available. The
backends must be healthy, capable of serving the same request, and designed
for multiple replicas. In-memory order state in this training API is not
shared between replicas, so do not scale it as a production service.

If you already have the repository's Kubernetes lab running, inspect its
Service and selected endpoints:

```bash
kubectl -n training get service orders-api -o wide
kubectl -n training describe service orders-api
kubectl -n training get endpoints orders-api
kubectl -n training get pods -o wide --show-labels
```

The Service selector should match the Pod labels. If Endpoints is empty, check
the selector, Pod labels, and readiness state before investigating external
DNS or ingress. A Kubernetes `ClusterIP` is reachable inside the cluster; it
is not automatically a public load balancer.

When diagnosing a real load-balanced route, check in order: client DNS answer,
frontend address/port, TLS termination and certificate, load-balancer health
checks, backend membership, network policy/firewall rules, then application
responses and logs.

## 11. Troubleshooting reference

| Symptom | First checks |
|---|---|
| Host cannot reach `localhost:8080` | `docker compose ps`, host port conflict, container health, `curl -v` |
| Peer container cannot resolve `orders-api` | Confirm both services share the Compose network; resolve from inside the client container |
| Host resolves a container service name unsuccessfully | Expected in this lab; use the published host port |
| DNS resolves but TCP connection is refused | Check listener/container state and the destination container port |
| TCP works but response is 404 | Check HTTP path, method, and route configuration |
| HTTP returns 400 | Check request format, `Content-Type`, and application validation |
| HTTPS handshake fails | Verify scheme, listener, hostname, certificate chain, expiry, and trust configuration |
| Kubernetes Service has no endpoints | Check selectors, Pod labels, readiness, and namespace |

Useful commands for this lab:

```bash
docker compose ps
docker compose logs --tail=100 orders-api java-metrics prometheus
curl -v --connect-timeout 3 http://localhost:8080/healthz
docker compose exec -T orders-api python -c 'import socket; print(socket.getaddrinfo("java-metrics",8081))'
```

Use `dig` to inspect DNS records for a hostname that is expected to be
available to the machine's resolver. Compose-only names are resolved inside
the Compose network, so host `dig java-metrics` is not an appropriate test.
`ss` is available on Linux; on macOS, use `lsof`; on Windows, use
`Get-NetTCPConnection`.

## 12. Stop the lab

Stop and remove the Compose containers and network:

```bash
docker compose down
```

This does not remove built Docker images or the named Grafana data volume. If
you intentionally want to erase the Grafana lab's saved local state too, see
the volume-reset warning in the [Grafana guide](grafana-guide.md) before using
`docker compose down -v`.

## Completion checklist

- [ ] Explain the request path from host to API container.
- [ ] Resolve a host name and a Compose service name from the correct network.
- [ ] Distinguish host port from container port.
- [ ] Show a successful TCP check and explain what it does not prove.
- [ ] Inspect HTTP status and headers using `curl -i` / `curl -v`.
- [ ] Explain how HTTP differs from HTTPS and where TLS can terminate.
- [ ] Stop and restore Java, recording evidence at each layer.
- [ ] Explain how a Kubernetes Service selects and routes to ready backends.
- [ ] Stop the Compose lab and record the recovery result.
