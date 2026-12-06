"""HMAC authentication for the local lab's two device agents.

Keys stay on disk outside source control. This is suitable for a loopback demo;
remote devices require TLS and separate key distribution before use.
"""

from hashlib import sha256
import hmac
import json
from pathlib import Path
import re
import secrets
from time import time
from uuid import uuid4


AGENTS = ("meeting", "download")
NONCE_PATTERN = re.compile(r"^[A-Za-z0-9_-]{16,64}$")


class AuthError(ValueError):
    pass


class AgentAuth:
    def __init__(self, key_path: str | Path | None = None, *, nonce_store=None,
                 clock=time) -> None:
        self._clock = clock
        self._nonce_store = nonce_store
        if key_path is None:
            self.keys = {agent: secrets.token_bytes(32) for agent in AGENTS}
        else:
            path = Path(key_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists():
                raw = json.loads(path.read_text(encoding="utf-8"))
                if set(raw) != set(AGENTS):
                    raise ValueError("agent key file must contain meeting and download keys")
                self.keys = {agent: bytes.fromhex(raw[agent]) for agent in AGENTS}
                if any(len(key) != 32 for key in self.keys.values()):
                    raise ValueError("agent keys must be 32 bytes")
            else:
                self.keys = {agent: secrets.token_bytes(32) for agent in AGENTS}
                with path.open("x", encoding="utf-8") as file:
                    json.dump({agent: key.hex() for agent, key in self.keys.items()}, file)

    @staticmethod
    def _message(method: str, path: str, timestamp: str, nonce: str, body: bytes) -> bytes:
        return (method + "\n" + path + "\n" + timestamp + "\n" + nonce + "\n").encode() + body

    def sign(self, agent_id: str, method: str, path: str, body: bytes,
             *, timestamp: int | None = None, nonce: str | None = None) -> dict[str, str]:
        if agent_id not in self.keys:
            raise AuthError("unknown agent")
        timestamp_str = str(int(self._clock()) if timestamp is None else timestamp)
        nonce_str = nonce or uuid4().hex
        digest = hmac.new(self.keys[agent_id],
                          self._message(method, path, timestamp_str, nonce_str, body),
                          sha256).hexdigest()
        return {"X-Agent-ID": agent_id, "X-Timestamp": timestamp_str,
                "X-Nonce": nonce_str, "X-Signature": digest}

    def verify(self, method: str, path: str, body: bytes, headers) -> str:
        agent_id = headers.get("X-Agent-ID", "")
        timestamp = headers.get("X-Timestamp", "")
        nonce = headers.get("X-Nonce", "")
        signature = headers.get("X-Signature", "")
        if agent_id not in self.keys or not NONCE_PATTERN.fullmatch(nonce):
            raise AuthError("invalid agent identity or nonce")
        try:
            sent_at = int(timestamp)
        except ValueError as exc:
            raise AuthError("invalid timestamp") from exc
        if abs(self._clock() - sent_at) > 60:
            raise AuthError("signature timestamp is outside the 60-second window")
        if not re.fullmatch(r"[0-9a-f]{64}", signature):
            raise AuthError("invalid signature")
        expected = hmac.new(
            self.keys[agent_id], self._message(method, path, timestamp, nonce, body), sha256
        ).hexdigest()
        if not hmac.compare_digest(expected, signature):
            raise AuthError("invalid signature")
        if self._nonce_store is not None and not self._nonce_store.accept_nonce(agent_id, nonce, sent_at):
            raise AuthError("replayed request")
        return agent_id
