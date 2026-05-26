"""
MongoDB Writer for Edge Node
Persists violation events and alarms to MongoDB.
Mirrors the storage pattern used by alarms_kafka/consumer.py and
alarms_kafka/unified_consumer.py so the same database can be read by
the alarms_kafka API (api.py) or any downstream consumer.
"""
import logging
import threading
import time
from datetime import datetime, timezone
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)

# Collection names – match alarms_kafka/unified_consumer.py COLLECTIONS
COLL_VIOLATIONS = "violations"
COLL_ALARMS     = "alarms"
COLL_INCIDENTS  = "incidents"


class MongoWriter:
    """
    Non-blocking MongoDB writer.
    All writes are dispatched to a background thread so they never stall
    the main detection pipeline.
    """

    def __init__(
        self,
        uri: str = "mongodb://localhost:27017/",
        database: str = "warehouse_safety",
    ):
        self._db = None
        self._lock = threading.Lock()
        self._stats: Dict = {
            "events_written": 0,
            "alarms_written": 0,
            "write_errors": 0,
        }

        try:
            from pymongo import MongoClient, ASCENDING, DESCENDING
            client = MongoClient(uri, serverSelectionTimeoutMS=5000)
            client.admin.command("ping")   # fail fast if unreachable
            self._db = client[database]
            self._create_indexes()
            logger.info(f"MongoDB writer connected: {uri} db={database}")
        except ImportError:
            logger.error("pymongo not installed. Run: pip install pymongo")
        except Exception as exc:
            logger.warning(f"MongoDB writer init failed: {exc}. Events will not be written to MongoDB.")
            self._db = None

    # ── Public API ────────────────────────────────────────────────────────────

    def write_event(self, payload: Dict[str, Any], snapshot_url: Optional[str] = None):
        """
        Persist a violation event document (non-blocking).
        snapshot_url is injected into the document if provided.
        """
        if self._db is None:
            return
        threading.Thread(
            target=self._write_event_sync,
            args=(payload, snapshot_url),
            daemon=True,
            name="mongo_event_write",
        ).start()

    def write_alarm(self, payload: Dict[str, Any]):
        """Persist an alarm document (non-blocking)."""
        if self._db is None:
            return
        threading.Thread(
            target=self._write_alarm_sync,
            args=(payload,),
            daemon=True,
            name="mongo_alarm_write",
        ).start()

    def get_stats(self) -> Dict:
        return dict(self._stats)

    # ── Internals ─────────────────────────────────────────────────────────────

    def _create_indexes(self):
        try:
            from pymongo import ASCENDING, DESCENDING
            col = self._db[COLL_VIOLATIONS]
            col.create_index([("timestamp", DESCENDING)])
            col.create_index([("camera_id", ASCENDING)])
            col.create_index([("severity", ASCENDING)])

            col2 = self._db[COLL_ALARMS]
            col2.create_index([("timestamp", DESCENDING)])
            col2.create_index([("camera_id", ASCENDING)])
        except Exception as exc:
            logger.warning(f"MongoDB: index creation failed: {exc}")

    def _write_event_sync(self, payload: Dict[str, Any], snapshot_url: Optional[str]):
        try:
            doc = {
                **payload,
                "received_at": datetime.now(timezone.utc).isoformat(),
                "source": "edge_device",
            }
            if snapshot_url:
                doc["snapshot_url"] = snapshot_url

            self._db[COLL_VIOLATIONS].insert_one(doc)
            with self._lock:
                self._stats["events_written"] += 1
            logger.debug(f"MongoDB: event written ({payload.get('id', '?')})")

            # Escalate to incidents collection if critical
            if str(payload.get("severity", "")).lower() == "critical":
                self._db[COLL_INCIDENTS].insert_one({
                    "event_id": payload.get("id"),
                    "camera_id": payload.get("camera_id"),
                    "rule_id": payload.get("rule_id"),
                    "severity": payload.get("severity"),
                    "timestamp": payload.get("timestamp"),
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "status": "open",
                })
        except Exception as exc:
            with self._lock:
                self._stats["write_errors"] += 1
            logger.warning(f"MongoDB: event write failed: {exc}")

    def _write_alarm_sync(self, payload: Dict[str, Any]):
        try:
            doc = {
                **payload,
                "received_at": datetime.now(timezone.utc).isoformat(),
                "acknowledged": False,
            }
            self._db[COLL_ALARMS].insert_one(doc)
            with self._lock:
                self._stats["alarms_written"] += 1
            logger.debug(f"MongoDB: alarm written (type={payload.get('alarm_type', '?')})")
        except Exception as exc:
            with self._lock:
                self._stats["write_errors"] += 1
            logger.warning(f"MongoDB: alarm write failed: {exc}")
