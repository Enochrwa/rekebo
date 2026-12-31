"""python3 -m unittest discover -s infra/alert-relay"""

import json
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

from relay import MAX_TEXT, make_handler, render

FIRING = {
    "alerts": [
        {
            "status": "firing",
            "labels": {"alertname": "ApiDown"},
            "annotations": {"summary": "API readiness\nprobe failing"},
        }
    ]
}


class RenderTests(unittest.TestCase):
    def test_one_line_with_severity_and_state(self) -> None:
        self.assertEqual(
            render("PAGE", FIRING), "[PAGE] FIRING ApiDown: API readiness probe failing"
        )

    def test_resolved_and_truncated(self) -> None:
        alert = {"status": "resolved", "labels": {"alertname": "x" * 2000}}
        text = render("TICKET", {"alerts": [alert]})
        self.assertTrue(text.startswith("[TICKET] RESOLVED"))
        self.assertEqual(len(text), MAX_TEXT)


class ServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.sent: list[str] = []
        self.failing: set[str] = set()

        def send(phone: str, text: str) -> None:
            if phone in self.failing:
                raise OSError("down")
            self.sent.append(phone)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(["+1", "+2"], send))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def post(self, path: str, body: bytes) -> int:
        url = f"http://127.0.0.1:{self.server.server_port}{path}"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=body), timeout=5) as r:
                return r.status
        except urllib.error.HTTPError as error:
            return error.code

    def test_delivers_to_every_phone_even_if_one_fails(self) -> None:
        self.failing = {"+1"}
        self.assertEqual(self.post("/page", json.dumps(FIRING).encode()), 204)
        self.assertEqual(self.sent, ["+2"])

    def test_nobody_reached_asks_for_a_retry(self) -> None:
        self.failing = {"+1", "+2"}
        self.assertEqual(self.post("/page", json.dumps(FIRING).encode()), 502)

    def test_bad_requests(self) -> None:
        self.assertEqual(self.post("/page", b"not json"), 400)
        self.assertEqual(self.post("/page", b"[1]"), 400)
        self.assertEqual(self.post("/other", b"{}"), 404)


if __name__ == "__main__":
    unittest.main()
