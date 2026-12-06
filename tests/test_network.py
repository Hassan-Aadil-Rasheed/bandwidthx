import unittest
from types import SimpleNamespace
from unittest.mock import patch

from bandwidthx.network import LocalNetworkObserver, format_observation


class NetworkObservationTests(unittest.TestCase):
    def test_labels_passive_observations_without_claiming_complete_client_list(self):
        observed = format_observation({"self": "192.168.1.12", "gateway": "192.168.1.1",
                                       "peers": ["192.168.1.1", "192.168.1.3", "192.168.1.3",
                                                 "8.8.8.8", "224.0.0.1"]})
        self.assertEqual([device["kind"] for device in observed["devices"]],
                         ["self", "gateway", "neighbor"])
        self.assertEqual(observed["devices"][2]["address"], "192.168.1.3")
        self.assertFalse(observed["complete_client_list"])
        self.assertNotIn("8.8.8.8", str(observed))

    def test_caches_query_and_handles_failure(self):
        calls = []

        def runner(*args, **kwargs):
            calls.append(1)
            return SimpleNamespace(stdout='{"gateway":"192.168.1.1","self":"192.168.1.12","peers":[]}')

        now = [0]
        with patch("bandwidthx.network.sys.platform", "win32"):
            observer = LocalNetworkObserver(clock=lambda: now[0], runner=runner)
            first = observer.snapshot()
            now[0] = 5
            self.assertEqual(observer.snapshot(), first)
            self.assertEqual(len(calls), 1)
            now[0] = 11
            observer.snapshot()
            self.assertEqual(len(calls), 2)
