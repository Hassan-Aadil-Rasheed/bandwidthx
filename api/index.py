"""Vercel entrypoint: every route is handled by the BandwidthX request handler.

State is kept per warm function instance, so the hosted market resets when the
platform starts a fresh instance. Live Wi-Fi telemetry needs the local app.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bandwidthx.server import HostedState, MarketHandler  # noqa: E402

_state = None


def _hosted_state() -> HostedState:
    global _state
    if _state is None:
        _state = HostedState()
    return _state


class handler(MarketHandler):
    def __init__(self, request, client_address, server):
        super().__init__(request, client_address, _hosted_state())
