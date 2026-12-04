#!/usr/bin/env python3
"""Dependency-free HTTP order API for the Shop Platform training lab."""

import json
import os
import queue
import ssl
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Optional
from urllib.parse import urlparse
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


MAX_BODY_BYTES = 64 * 1024
HEC_QUEUE_SIZE = 1000
orders: list[dict[str, Any]] = []
orders_created = 0
http_errors = 0
state_lock = threading.Lock()


def send_hec_event(
    event: dict[str, Any],
    *,
    url: str,
    token: str,
    index: str,
    sourcetype: str,
    insecure_tls: bool,
) -> None:
    parsed_url = urlparse(url)
    if parsed_url.scheme != "https" or not parsed_url.hostname:
        raise ValueError("Splunk HEC URL must be an HTTPS URL with a hostname")

    ssl_context = None
    if insecure_tls:
        if parsed_url.hostname not in {"splunk", "localhost", "127.0.0.1", "::1"}:
            raise ValueError("insecure TLS is allowed only for a local Splunk endpoint")
        ssl_context = ssl._create_unverified_context()

    payload = json.dumps(
        {"event": event, "index": index, "sourcetype": sourcetype},
        separators=(",", ":"),
    ).encode("utf-8")
    request = Request(
        url,
        data=payload,
        headers={
            "Authorization": f"Splunk {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=5, context=ssl_context) as response:
            result = json.loads(response.read())
    except HTTPError as exc:
        raise RuntimeError(f"Splunk HEC returned HTTP {exc.code}") from exc
    except URLError as exc:
        raise RuntimeError(f"could not reach Splunk HEC: {exc.reason}") from exc
    except json.JSONDecodeError as exc:
        raise RuntimeError("Splunk HEC returned an invalid JSON response") from exc
    except OSError as exc:
        raise RuntimeError(f"Splunk HEC request failed: {exc}") from exc

    if not isinstance(result, dict) or result.get("code") != 0:
        raise RuntimeError(f"Splunk HEC rejected the event: {result}")


class SplunkHECForwarder:
    def __init__(
        self,
        *,
        url: str,
        token: str,
        index: str,
        sourcetype: str,
        insecure_tls: bool,
    ) -> None:
        self.url = url
        self.token = token
        self.index = index
        self.sourcetype = sourcetype
        self.insecure_tls = insecure_tls
        self.events: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=HEC_QUEUE_SIZE)
        self.worker = threading.Thread(
            target=self._send_events,
            name="splunk-hec-forwarder",
            daemon=True,
        )
        self.worker.start()

    def submit(self, event: dict[str, Any]) -> None:
        try:
            self.events.put_nowait(event)
        except queue.Full:
            print(
                json.dumps(
                    {
                        "level": "ERROR",
                        "message": "splunk_hec_queue_full",
                    }
                ),
                file=sys.stderr,
                flush=True,
            )

    def _send_events(self) -> None:
        while True:
            event = self.events.get()
            try:
                send_hec_event(
                    event,
                    url=self.url,
                    token=self.token,
                    index=self.index,
                    sourcetype=self.sourcetype,
                    insecure_tls=self.insecure_tls,
                )
            except (RuntimeError, ValueError) as exc:
                print(
                    json.dumps(
                        {
                            "level": "ERROR",
                            "message": "splunk_hec_delivery_failed",
                            "error": str(exc),
                        }
                    ),
                    file=sys.stderr,
                    flush=True,
                )
            finally:
                self.events.task_done()


def create_hec_forwarder() -> Optional[SplunkHECForwarder]:
    token = os.environ.get("SPLUNK_HEC_TOKEN")
    if not token:
        return None

    insecure_tls_value = os.environ.get("SPLUNK_HEC_INSECURE_TLS", "false").lower()
    if insecure_tls_value not in {"true", "false", "1", "0"}:
        raise SystemExit("SPLUNK_HEC_INSECURE_TLS must be true or false")
    return SplunkHECForwarder(
        url=os.environ.get(
            "SPLUNK_HEC_URL",
            "https://127.0.0.1:8088/services/collector/event",
        ),
        token=token,
        index=os.environ.get("SPLUNK_INDEX", "main"),
        sourcetype=os.environ.get("SPLUNK_SOURCETYPE", "shop:orders"),
        insecure_tls=insecure_tls_value in {"true", "1"},
    )


hec_forwarder = create_hec_forwarder()


def json_bytes(value: Any) -> bytes:
    return json.dumps(value, separators=(",", ":")).encode("utf-8")


class OrderHandler(BaseHTTPRequestHandler):
    server_version = "ShopTrainingAPI/1.0"

    def log_message(self, fmt: str, *args: Any) -> None:
        record = {
            "level": "INFO",
            "message": fmt % args,
            "client": self.client_address[0],
        }
        print(json.dumps(record), flush=True)
        if hec_forwarder is not None:
            hec_forwarder.submit(record)

    def send_json(self, status: int, value: Any) -> None:
        global http_errors
        if status >= 400:
            with state_lock:
                http_errors += 1
        body = json_bytes(value)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/healthz":
            self.send_json(200, {"status": "ok"})
        elif path == "/readyz":
            ready = os.environ.get("APP_READY", "true").lower() == "true"
            self.send_json(200 if ready else 503, {"ready": ready})
        elif path == "/orders":
            with state_lock:
                result = list(orders)
            self.send_json(200, {"orders": result})
        elif path == "/metrics":
            with state_lock:
                created = orders_created
                errors = http_errors
            body = (
                "# HELP orders_created_total Number of orders accepted.\n"
                "# TYPE orders_created_total counter\n"
                f"orders_created_total {created}\n"
                "# HELP http_errors_total Number of error responses.\n"
                "# TYPE http_errors_total counter\n"
                f"http_errors_total {errors}\n"
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_json(404, {"error": "not found"})

    def do_POST(self) -> None:
        global orders_created
        if urlparse(self.path).path != "/orders":
            self.send_json(404, {"error": "not found"})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_json(400, {"error": "invalid Content-Length"})
            return
        if length <= 0 or length > MAX_BODY_BYTES:
            self.send_json(400, {"error": "body size must be between 1 and 65536 bytes"})
            return

        try:
            payload = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self.send_json(400, {"error": "request body must be valid JSON"})
            return
        if not isinstance(payload, dict):
            self.send_json(400, {"error": "request body must be a JSON object"})
            return

        customer = payload.get("customer")
        item = payload.get("item")
        quantity = payload.get("quantity")
        if (
            not isinstance(customer, str)
            or not customer.strip()
            or not isinstance(item, str)
            or not item.strip()
            or isinstance(quantity, bool)
            or not isinstance(quantity, int)
            or quantity < 1
        ):
            self.send_json(
                400,
                {"error": "customer and item must be non-empty strings; quantity must be a positive integer"},
            )
            return

        with state_lock:
            order_id = len(orders) + 1
            order = {
                "id": order_id,
                "customer": customer.strip(),
                "item": item.strip(),
                "quantity": quantity,
            }
            orders.append(order)
            orders_created += 1
        self.send_json(201, order)


def main() -> None:
    try:
        port = int(os.environ.get("PORT", "8080"))
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError as exc:
        raise SystemExit("PORT must be an integer from 1 to 65535") from exc

    server = ThreadingHTTPServer(("0.0.0.0", port), OrderHandler)
    print(json.dumps({"level": "INFO", "message": "server_started", "port": port}), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print(json.dumps({"level": "INFO", "message": "shutdown_requested"}), flush=True)
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
