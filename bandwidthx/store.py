"""SQLite audit history for simulated rounds and lease obligations."""

from dataclasses import asdict
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from threading import Lock
from uuid import uuid4

from .auction import AuctionResult


def _canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


class AuditStore:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._lock = Lock()
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys=ON")
        with self._db:
            self._db.executescript("""
                CREATE TABLE IF NOT EXISTS rounds (
                    round_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    round_number INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    UNIQUE(session_id, round_number)
                );
                CREATE TABLE IF NOT EXISTS leases (
                    lease_id TEXT PRIMARY KEY,
                    round_id TEXT NOT NULL REFERENCES rounds(round_id),
                    agent_id TEXT NOT NULL,
                    extra_mbps INTEGER NOT NULL,
                    accepted_cost INTEGER NOT NULL,
                    service_status TEXT NOT NULL,
                    settlement_status TEXT NOT NULL,
                    verification_status TEXT NOT NULL,
                    UNIQUE(round_id, agent_id)
                );
                CREATE TABLE IF NOT EXISTS measurements (
                    measurement_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    round_number INTEGER NOT NULL,
                    lease_id TEXT,
                    agent_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    allocated_mbps INTEGER NOT NULL,
                    buyer_mbps REAL NOT NULL,
                    seller_mbps REAL NOT NULL,
                    buyer_bytes INTEGER NOT NULL,
                    seller_bytes INTEGER NOT NULL,
                    verification_status TEXT NOT NULL,
                    price_per_gb INTEGER NOT NULL DEFAULT 0,
                    quoted_millicredits INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS settings (
                    name TEXT PRIMARY KEY,
                    value INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS wallet_accounts (
                    role TEXT PRIMARY KEY,
                    address TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS audit_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_json TEXT NOT NULL,
                    previous_hash TEXT NOT NULL,
                    event_hash TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS used_nonces (
                    agent_id TEXT NOT NULL,
                    nonce TEXT NOT NULL,
                    timestamp INTEGER NOT NULL,
                    PRIMARY KEY(agent_id, nonce)
                );
            """)
            columns = {row[1] for row in self._db.execute("PRAGMA table_info(leases)")}
            if "verification_status" not in columns:
                self._db.execute(
                    "ALTER TABLE leases ADD COLUMN verification_status TEXT NOT NULL DEFAULT 'unverified'"
                )
            measurement_columns = {row[1] for row in self._db.execute("PRAGMA table_info(measurements)")}
            if "price_per_gb" not in measurement_columns:
                self._db.execute("ALTER TABLE measurements ADD COLUMN price_per_gb INTEGER NOT NULL DEFAULT 0")
            if "quoted_millicredits" not in measurement_columns:
                self._db.execute("ALTER TABLE measurements ADD COLUMN quoted_millicredits INTEGER NOT NULL DEFAULT 0")
            self._db.execute("INSERT OR IGNORE INTO settings VALUES ('price_per_gb', 2)")
            self._db.execute("INSERT OR IGNORE INTO wallet_accounts VALUES ('buyer', '')")
            self._db.execute("INSERT OR IGNORE INTO wallet_accounts VALUES ('seller', '')")

    def wallet_accounts(self) -> dict[str, str]:
        with self._lock:
            rows = self._db.execute("SELECT role, address FROM wallet_accounts").fetchall()
            data = {row["role"]: row["address"] for row in rows}
            return {"buyer_account": data.get("buyer", ""), "seller_account": data.get("seller", "")}

    def set_wallet_accounts(self, *, buyer_account: str, seller_account: str) -> dict[str, str]:
        with self._lock, self._db:
            self._db.execute("UPDATE wallet_accounts SET address=? WHERE role='buyer'", (buyer_account,))
            self._db.execute("UPDATE wallet_accounts SET address=? WHERE role='seller'", (seller_account,))
        return {"buyer_account": buyer_account, "seller_account": seller_account}

    def price_per_gb(self) -> int:
        with self._lock:
            return self._db.execute("SELECT value FROM settings WHERE name='price_per_gb'").fetchone()[0]

    def set_price_per_gb(self, value: int) -> int:
        if type(value) is not int or not 1 <= value <= 100:
            raise ValueError("price_per_gb must be a whole number from 1 to 100")
        with self._lock, self._db:
            self._db.execute("UPDATE settings SET value=? WHERE name='price_per_gb'", (value,))
        return value

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def accept_nonce(self, agent_id: str, nonce: str, timestamp: int) -> bool:
        with self._lock, self._db:
            self._db.execute("DELETE FROM used_nonces WHERE timestamp < ?", (timestamp - 180,))
            try:
                self._db.execute(
                    "INSERT INTO used_nonces VALUES (?,?,?)", (agent_id, nonce, timestamp)
                )
            except sqlite3.IntegrityError:
                return False
            return True

    def record_round(self, session_id: str, result: AuctionResult) -> dict[str, str]:
        round_id = f"{session_id}:{result.round_number}"
        created_at = datetime.now(timezone.utc).isoformat()
        leases = {
            allocation.agent_id: uuid4().hex
            for allocation in result.allocations if allocation.extra_mbps > 0
        }
        event = {
            "type": "auction_cleared", "round_id": round_id,
            "created_at": created_at, "result": asdict(result), "leases": leases,
        }
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO rounds VALUES (?,?,?,?,?)",
                (round_id, session_id, result.round_number, created_at, _canonical(asdict(result))),
            )
            for allocation in result.allocations:
                if allocation.agent_id in leases:
                    self._db.execute(
                        "INSERT INTO leases VALUES (?,?,?,?,?,?,?,?)",
                        (leases[allocation.agent_id], round_id, allocation.agent_id,
                         allocation.extra_mbps, allocation.accepted_cost,
                         "allocated", "pending_verification", "unverified"),
                    )
            previous = self._db.execute(
                "SELECT event_hash FROM audit_events ORDER BY event_id DESC LIMIT 1"
            ).fetchone()
            previous_hash = previous[0] if previous else "0" * 64
            event_json = _canonical(event)
            event_hash = sha256((previous_hash + event_json).encode("utf-8")).hexdigest()
            self._db.execute(
                "INSERT INTO audit_events(event_json,previous_hash,event_hash) VALUES (?,?,?)",
                (event_json, previous_hash, event_hash),
            )
        return leases

    def mark_expired(self, lease_ids: dict[str, str]) -> None:
        with self._lock, self._db:
            for lease_id in lease_ids.values():
                self._db.execute(
                    "UPDATE leases SET service_status='expired' WHERE lease_id=?",
                    (lease_id,),
                )

    def record_measurement(self, *, session_id: str, round_number: int,
                           lease_id: str | None, agent_id: str, allocated_mbps: int,
                           buyer_mbps: float, seller_mbps: float, buyer_bytes: int,
                           seller_bytes: int, verification_status: str) -> str:
        measurement_id = uuid4().hex
        created_at = datetime.now(timezone.utc).isoformat()
        price = self.price_per_gb()
        # Decimal GB; this is a quote for the isolated lab, never a charge.
        quoted_millicredits = ((buyer_bytes * price * 1000 + 500_000_000) // 1_000_000_000
                               if lease_id is not None and verification_status == "lab_verified" else 0)
        event = {
            "type": "lab_measurement", "measurement_id": measurement_id,
            "session_id": session_id, "round_number": round_number,
            "lease_id": lease_id, "agent_id": agent_id,
            "allocated_mbps": allocated_mbps, "buyer_mbps": buyer_mbps,
            "seller_mbps": seller_mbps, "buyer_bytes": buyer_bytes,
            "seller_bytes": seller_bytes, "verification_status": verification_status,
            "created_at": created_at,
            "price_per_gb": price, "quoted_millicredits": quoted_millicredits,
        }
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO measurements VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (measurement_id, session_id, round_number, lease_id, agent_id,
                 created_at, allocated_mbps, buyer_mbps, seller_mbps,
                 buyer_bytes, seller_bytes, verification_status, price, quoted_millicredits),
            )
            if lease_id is not None:
                self._db.execute(
                    "UPDATE leases SET verification_status=? WHERE lease_id=?",
                    (verification_status, lease_id),
                )
            previous = self._db.execute(
                "SELECT event_hash FROM audit_events ORDER BY event_id DESC LIMIT 1"
            ).fetchone()
            previous_hash = previous[0] if previous else "0" * 64
            event_json = _canonical(event)
            event_hash = sha256((previous_hash + event_json).encode("utf-8")).hexdigest()
            self._db.execute(
                "INSERT INTO audit_events(event_json,previous_hash,event_hash) VALUES (?,?,?)",
                (event_json, previous_hash, event_hash),
            )
        return measurement_id

    def history(self, limit: int = 30) -> dict:
        with self._lock:
            rounds = [dict(row) for row in self._db.execute(
                "SELECT round_id,session_id,round_number,created_at FROM rounds "
                "ORDER BY created_at DESC, round_id DESC LIMIT ?", (limit,)
            )]
            leases = [dict(row) for row in self._db.execute(
                "SELECT lease_id,round_id,agent_id,extra_mbps,accepted_cost,"
                "service_status,settlement_status,verification_status FROM leases "
                "ORDER BY rowid DESC LIMIT ?", (limit * 2,)
            )]
            measurements = [dict(row) for row in self._db.execute(
                "SELECT measurement_id,session_id,round_number,lease_id,agent_id,"
                "created_at,allocated_mbps,buyer_mbps,seller_mbps,"
                "buyer_bytes,price_per_gb,quoted_millicredits,verification_status "
                "FROM measurements ORDER BY created_at DESC LIMIT ?",
                (limit * 2,),
            )]
            usage = dict(self._db.execute(
                "SELECT COALESCE(SUM(buyer_bytes),0) AS buyer_bytes, "
                "COALESCE(SUM(quoted_millicredits),0) AS quoted_millicredits "
                "FROM measurements WHERE verification_status='lab_verified' AND price_per_gb>0"
            ).fetchone())
            return {"rounds": rounds, "leases": leases, "measurements": measurements,
                    "usage": usage}

    def settlement_readiness(self) -> dict:
        """Only independently verified, delivered router service may enter a batch."""
        with self._lock:
            row = self._db.execute("""
                SELECT COUNT(*) AS total,
                    SUM(CASE WHEN service_status='delivered'
                                  AND verification_status='router_verified'
                                  AND settlement_status='pending_verification'
                             THEN 1 ELSE 0 END) AS eligible,
                    SUM(CASE WHEN settlement_status='settled' THEN 1 ELSE 0 END) AS settled
                FROM leases
            """).fetchone()
            return {"total_leases": row["total"], "eligible_leases": row["eligible"],
                    "settled_leases": row["settled"], "batch_interval_seconds": 60,
                    "batching_active": False,
                    "reason": "Router service verification and an eligible account holder are required before settlement."}

    def ledger_summary(self) -> dict:
        """Summarize hash-chained audit events and pre-settlement ledger figures."""
        audit_valid = self.audit_integrity()
        with self._lock:
            event_count = self._db.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0]
            obligation_credits = self._db.execute(
                "SELECT COALESCE(SUM(accepted_cost),0) FROM leases"
            ).fetchone()[0]
            quoted_millicredits = self._db.execute(
                "SELECT COALESCE(SUM(quoted_millicredits),0) FROM measurements "
                "WHERE verification_status='lab_verified' AND price_per_gb>0"
            ).fetchone()[0]
        return {
            "audit_chain_valid": audit_valid,
            "audit_event_count": event_count,
            "accepted_obligation_credits": obligation_credits,
            "quoted_usage_millicredits": quoted_millicredits,
            "settled_revenue_tinybars": 0,
            "operating_costs_tinybars": 0,
            "net_profit_tinybars": 0,
            "counterparty_verified": False,
        }

    def record_audit_event(self, event: dict) -> str:
        """Append an event (such as an x402 receipt) to the hash chain."""
        with self._lock, self._db:
            previous = self._db.execute(
                "SELECT event_hash FROM audit_events ORDER BY event_id DESC LIMIT 1"
            ).fetchone()
            previous_hash = previous[0] if previous else "0" * 64
            event_json = _canonical(event)
            event_hash = sha256((previous_hash + event_json).encode("utf-8")).hexdigest()
            self._db.execute(
                "INSERT INTO audit_events(event_json,previous_hash,event_hash) VALUES (?,?,?)",
                (event_json, previous_hash, event_hash),
            )
            return event_hash

    def audit_integrity(self) -> bool:
        with self._lock:
            previous = "0" * 64
            for row in self._db.execute(
                "SELECT event_json,previous_hash,event_hash FROM audit_events ORDER BY event_id"
            ):
                if row["previous_hash"] != previous:
                    return False
                expected = sha256((previous + row["event_json"]).encode("utf-8")).hexdigest()
                if row["event_hash"] != expected:
                    return False
                previous = row["event_hash"]
            return True
