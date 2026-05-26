"""
Redis Client for Edge Node
Publishes real-time alerts to a Redis pub/sub channel so dashboards
connected to alarms_kafka/api.py (WebSocket /ws/alerts) receive them
instantly without polling MongoDB.
Mirrors the Redis pattern in alarms_kafka/unified_consumer.py.
"""
import json
import logging
import threading
import time
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

DEFAULT_CHANNEL = "safety_alerts"


class RedisAlertPublisher:
    """
    Publishes alert payloads to a Redis pub/sub channel.
    Publish calls are non-blocking (background thread).
    """

    def __init__(
        self,
        url: str = "redis://localhost:6379",
        channel: str = DEFAULT_CHANNEL,
        alert_severities: tuple = ("critical", "high"),
    ):
        self._channel = channel
        self._alert_severities = alert_severities
        self._client = None
        self._lock = threading.Lock()
        self._stats: Dict = {
            "alerts_published": 0,
            "publish_errors": 0,
        }

        try:
            import redis as redislib
            self._client = redislib.from_url(url, decode_responses=True,
                                              socket_connect_timeout=5)
            self._client.ping()
            logger.info(f"Redis alert publisher connected: {url} channel={channel}")
        except ImportError:
            logger.error("redis package not installed. Run: pip install redis")
        except Exception as exc:
            logger.warning(f"Redis publisher init failed: {exc}. Real-time alerts will be disabled.")
            self._client = None

    # ── Public API ────────────────────────────────────────────────────────────

    def publish_alert(self, payload: Dict[str, Any]):
        """
        Publish a violation or alarm payload to the Redis channel (non-blocking).
        Only payloads with severity in alert_severities are published.
        """
        if self._client is None:
            return

        sev = str(payload.get("severity", "")).lower()
        if sev not in self._alert_severities:
            return

        threading.Thread(
            target=self._publish_sync,
            args=(payload,),
            daemon=True,
            name="redis_pub",
        ).start()

    def get_stats(self) -> Dict:
        return dict(self._stats)

    # ── Internals ─────────────────────────────────────────────────────────────

    def _publish_sync(self, payload: Dict[str, Any]):
        try:
            message = json.dumps({
                **payload,
                "_published_at": time.time(),
            })
            self._client.publish(self._channel, message)
            with self._lock:
                self._stats["alerts_published"] += 1
            logger.debug(
                f"Redis: published alert "
                f"(camera={payload.get('camera_id')}, "
                f"severity={payload.get('severity')})"
            )
        except Exception as exc:
            with self._lock:
                self._stats["publish_errors"] += 1
            logger.warning(f"Redis: publish failed: {exc}")
