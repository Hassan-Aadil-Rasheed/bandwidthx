import unittest
from types import SimpleNamespace
from unittest.mock import patch

from bandwidthx.network import LocalNetworkObserver, classify, format_observation, scan_targets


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

    def test_includes_stale_entries_and_clean_host_names(self):
        observed = format_observation({"self": "192.168.1.12", "gateway": "192.168.1.1", "peers": [
            {"ip": "192.168.1.20", "state": "Stale", "name": "pixel-7.lan"},
            {"ip": "192.168.1.9", "state": "Reachable", "name": "<script>"},
            {"ip": "192.168.1.1", "state": "Reachable"}]})
        neighbors = [d for d in observed["devices"] if d["kind"] == "neighbor"]
        self.assertEqual([d["address"] for d in neighbors], ["192.168.1.9", "192.168.1.20"])
        self.assertEqual(neighbors[0]["name"], "LAN device")
        self.assertEqual(neighbors[1]["name"], "pixel-7")
        self.assertEqual(neighbors[1]["status"], "seen recently")
        self.assertEqual(observed["devices"][1]["status"], "reachable now")

    def test_scan_targets_stay_within_a_private_slash_24(self):
        targets = scan_targets("192.168.1.12", 16)
        self.assertEqual(len(targets), 253)
        self.assertNotIn("192.168.1.12", targets)
        self.assertTrue(all(t.startswith("192.168.1.") for t in targets))
        self.assertEqual(scan_targets(None, 24), [])

    def test_scan_remembers_devices_the_cache_later_drops(self):
        scripts = []

        def runner(command, **kwargs):
            script = command[-1]
            scripts.append(script)
            if "SendPingAsync" in script:
                return SimpleNamespace(stdout='{"peers":[{"ip":"192.168.1.20","state":"Replied","name":null},'
                                              '{"ip":"192.168.1.30","state":"Resolved","name":"tv.lan"}]}')
            return SimpleNamespace(stdout='{"gateway":"192.168.1.1","self":"192.168.1.12","prefix":24,"peers":[]}')

        now = [0]
        with patch("bandwidthx.network.sys.platform", "win32"):
            observer = LocalNetworkObserver(clock=lambda: now[0], runner=runner, prober=lambda ips: {})
            result = observer.scan()
            scan_script = next(script for script in scripts if "SendPingAsync" in script)
            self.assertIn("'192.168.1.254'", scan_script)
            addresses = {d["address"]: d for d in result["devices"]}
            self.assertEqual(addresses["192.168.1.30"]["name"], "tv")
            self.assertEqual(addresses["192.168.1.20"]["status"], "answered scan")
            self.assertEqual(observer.last_scan, {"probed": 253, "found": 2})
            now[0] = 16 * 60
            later = observer.snapshot()
            self.assertNotIn("192.168.1.30", str(later))

    def test_classifies_devices_with_evidence(self):
        self.assertEqual(classify({"name": "Android_E4C1UBQ6"})["device_type"], "phone")
        self.assertEqual(classify({"name": "Adils-MacBook-Pro"})["device_type"], "computer")
        self.assertEqual(classify({"name": "Living-Room-TV"})["device_type"], "tv")
        self.assertEqual(classify({"ports": [62078]})["type_basis"], "iPhone/iPad sync service")
        self.assertEqual(classify({"ports": [445]})["device_type"], "computer")
        windows = classify({"ttl": 128})
        self.assertEqual((windows["device_type"], windows["type_confident"]), ("computer", False))
        private = classify({"private": True, "ttl": 64})
        self.assertEqual((private["device_type"], private["type_confident"]), ("phone", False))
        self.assertEqual(classify({})["device_type"], "unknown")
        unnamed = format_observation({"self": "192.168.1.12", "gateway": "192.168.1.1",
                                      "peers": [{"ip": "192.168.1.9", "state": "Stale", "private": True}]})
        self.assertEqual(unnamed["devices"][2]["name"], "Phone")
        self.assertNotIn("private", unnamed["devices"][2])
