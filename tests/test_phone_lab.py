import json
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from demo.phone_lab import DATA_BYTES, PhoneLabServer, private_bind_address


class PhoneLabTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = PhoneLabServer(("127.0.0.1", 0), token="test-token")
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}/s/test-token"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def post(self, route, data):
        request = Request(self.base + route, data=json.dumps(data).encode(),
                          headers={"Content-Type": "application/json"})
        with urlopen(request) as response:
            return json.load(response)

    def test_two_phone_transfer_and_result_validation(self):
        with self.assertRaises(HTTPError) as hidden:
            urlopen(self.base.replace("test-token", "wrong-token") + "/api/state")
        self.assertEqual(hidden.exception.code, 404)
        with self.assertRaises(HTTPError) as early:
            urlopen(self.base + "/api/data?client=a&run=1")
        self.assertEqual(early.exception.code, 409)

        self.post("/api/ready", {"client": "a"})
        self.assertIsNone(self.server.snapshot()["start_in_ms"])
        self.post("/api/ready", {"client": "b"})
        self.assertIsNotNone(self.server.snapshot()["start_in_ms"])
        time.sleep(3.1)

        def download(client):
            started = time.monotonic()
            with urlopen(self.base + f"/api/data?client={client}&run=1", timeout=30) as response:
                body = response.read()
            return client, len(body), max(1, round((time.monotonic() - started) * 1000))

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(download, ("a", "b")))
        for client, byte_count, duration_ms in results:
            self.assertEqual(byte_count, DATA_BYTES)
            saved = self.post("/api/result", {"client": client, "run_id": 1,
                                              "bytes": byte_count, "duration_ms": duration_ms})
            self.assertGreater(saved["client_mbps"], 0)
        state = self.server.snapshot()
        self.assertEqual(set(state["results"]), {"a", "b"})
        self.assertFalse(state["router_controlled"])
        self.assertFalse(state["payment_enabled"])
        self.assertEqual(self.post("/api/reset", {})["run_id"], 2)
        self.assertFalse(self.server.snapshot()["results"])

    def test_private_bind_validation(self):
        self.assertEqual(private_bind_address("192.168.1.12"), "192.168.1.12")
        for address in ("127.0.0.1", "0.0.0.0", "8.8.8.8", "224.0.0.1"):
            with self.assertRaises(ValueError):
                private_bind_address(address)

    def test_one_phone_can_start_without_phone_b(self):
        server = PhoneLabServer(("127.0.0.1", 0), token="one-phone", clients=("a",))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}/s/one-phone"
        try:
            with self.assertRaises(HTTPError) as absent:
                urlopen(base + "/b")
            self.assertEqual(absent.exception.code, 404)
            ready = Request(base + "/api/ready", data=b'{"client":"a"}',
                            headers={"Content-Type": "application/json"})
            with urlopen(ready) as response:
                self.assertEqual(json.load(response)["ready"], ["a"])
            self.assertIsNotNone(server.snapshot()["start_in_ms"])
            time.sleep(3.1)
            with urlopen(base + "/api/data?client=a&run=1", timeout=30) as response:
                self.assertEqual(len(response.read()), DATA_BYTES)
            result = Request(base + "/api/result",
                data=json.dumps({"client": "a", "run_id": 1, "bytes": DATA_BYTES,
                                 "duration_ms": 1000}).encode(),
                headers={"Content-Type": "application/json"})
            with urlopen(result) as response:
                self.assertGreater(json.load(response)["client_mbps"], 0)
            self.assertEqual(set(server.snapshot()["results"]), {"a"})
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    unittest.main()
