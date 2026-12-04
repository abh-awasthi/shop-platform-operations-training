import json
import os
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from unittest.mock import patch

from app.main import OrderHandler, orders
import app.main as application


class OrderApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), OrderHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.port = cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def setUp(self):
        with application.state_lock:
            orders.clear()
            application.orders_created = 0
            application.http_errors = 0

    def request(self, method, path, body=None):
        connection = HTTPConnection("127.0.0.1", self.port, timeout=2)
        encoded = None if body is None else json.dumps(body)
        headers = {"Content-Type": "application/json"} if encoded else {}
        connection.request(method, path, body=encoded, headers=headers)
        response = connection.getresponse()
        result = response.status, response.read()
        connection.close()
        return result

    def test_health_and_readiness_are_separate(self):
        self.assertEqual(self.request("GET", "/healthz")[0], 200)
        with patch.dict(os.environ, {"APP_READY": "false"}):
            self.assertEqual(self.request("GET", "/readyz")[0], 503)
        self.assertEqual(self.request("GET", "/healthz")[0], 200)

    def test_create_and_list_order(self):
        status, body = self.request(
            "POST",
            "/orders",
            {"customer": "Ada", "item": "book", "quantity": 2},
        )
        self.assertEqual(status, 201)
        self.assertEqual(json.loads(body)["id"], 1)
        status, body = self.request("GET", "/orders")
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(body)["orders"]), 1)

    def test_rejects_invalid_order_and_reports_error_metric(self):
        status, _ = self.request(
            "POST",
            "/orders",
            {"customer": "Ada", "item": "book", "quantity": True},
        )
        self.assertEqual(status, 400)
        status, body = self.request("GET", "/metrics")
        self.assertEqual(status, 200)
        self.assertIn(b"http_errors_total 1", body)
        self.assertIn(b"orders_created_total 0", body)

    def test_unknown_route_returns_not_found(self):
        status, body = self.request("GET", "/missing")
        self.assertEqual(status, 404)
        self.assertEqual(json.loads(body), {"error": "not found"})

    def test_splunk_hec_event_contains_token_and_metadata(self):
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return None

            def read(self):
                return b'{"text":"Success","code":0}'

        with patch("app.main.urlopen", return_value=FakeResponse()) as urlopen:
            application.send_hec_event(
                {"level": "INFO", "message": "GET /healthz", "client": "127.0.0.1"},
                url="https://splunk:8088/services/collector/event",
                token="training-token",
                index="main",
                sourcetype="shop:orders",
                insecure_tls=True,
            )

        request = urlopen.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), "Splunk training-token")
        self.assertEqual(
            json.loads(request.data),
            {
                "event": {
                    "level": "INFO",
                    "message": "GET /healthz",
                    "client": "127.0.0.1",
                },
                "index": "main",
                "sourcetype": "shop:orders",
            },
        )

    def test_insecure_tls_is_restricted_to_local_endpoints(self):
        with self.assertRaisesRegex(ValueError, "local Splunk endpoint"):
            application.send_hec_event(
                {"level": "INFO"},
                url="https://splunk.example.com:8088/services/collector/event",
                token="training-token",
                index="main",
                sourcetype="shop:orders",
                insecure_tls=True,
            )


if __name__ == "__main__":
    unittest.main()
