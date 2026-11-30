import unittest
from pathlib import Path
from unittest.mock import Mock

from coinbot.config import Config
from coinbot.dashboard import create_app


class ReleaseConfigurationTests(unittest.TestCase):
    def test_sample_does_not_enable_a_device(self):
        path = Path(__file__).resolve().parents[1] / "config.example.yaml"
        config = Config.load(path)
        self.assertEqual(config.devices, [])
        self.assertEqual(config.get("runtime.dashboard_port"), 18765)

    def test_dashboard_rejects_nonlocal_host_and_cross_origin_actions(self):
        orchestrator = Mock()
        client = create_app(orchestrator).test_client()
        self.assertEqual(client.get("/api/state", base_url="http://example.invalid").status_code, 400)
        foreign = client.post("/api/stop", headers={"Origin": "https://example.invalid"})
        self.assertEqual(foreign.status_code, 403)
        orchestrator.stop.assert_not_called()
        local = client.post("/api/stop", headers={"Origin": "http://localhost"})
        self.assertEqual(local.status_code, 200)
        orchestrator.stop.assert_called_once()
