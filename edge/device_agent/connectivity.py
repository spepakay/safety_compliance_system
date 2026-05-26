"""
Connectivity Module
Store-and-forward queue for event persistence during connectivity loss
"""
import logging
import threading
import time
import json
import sqlite3
from pathlib import Path
from typing import Optional, List, Dict, Any, Callable
from dataclasses import dataclass
from queue import Queue, Empty
import base64

logger = logging.getLogger(__name__)


@dataclass
class QueuedEvent:
    """An event queued for upload"""
    id: str
    camera_id: str
    rule_id: str
    timestamp: float
    severity: str
    payload: Dict[str, Any]
    retry_count: int = 0
    queued_at: float = 0.0
    last_attempt: Optional[float] = None


class StoreAndForwardQueue:
    """
    Persistent queue for events during connectivity loss
    Uses SQLite for durability
    """

    def __init__(self,
                 db_path: str = '/tmp/event_queue.db',
                 max_queue_size: int = 10000,
                 max_retry_count: int = 5,
                 retry_delay_seconds: float = 30.0):
        """
        Initialize store-and-forward queue

        Args:
            db_path: Path to SQLite database file
            max_queue_size: Maximum events to store
            max_retry_count: Maximum retry attempts per event
            retry_delay_seconds: Delay between retry attempts
        """
        self.db_path = Path(db_path)
        self.max_queue_size = max_queue_size
        self.max_retry_count = max_retry_count
        self.retry_delay_seconds = retry_delay_seconds

        # Ensure directory exists
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        # Initialize database
        self._init_db()

        # In-memory queue for fast access
        self._memory_queue: Queue = Queue()

        # Threading
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._upload_thread: Optional[threading.Thread] = None

        # Upload handler callback
        self._upload_handler: Optional[Callable[[QueuedEvent], bool]] = None

        # Statistics
        self._stats = {
            'events_queued': 0,
            'events_uploaded': 0,
            'events_failed': 0,
            'events_dropped': 0,
            'retries': 0
        }

        logger.info(f"Store-and-forward queue initialized: {db_path}")

    def _init_db(self):
        """Initialize SQLite database"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS events (
                id TEXT PRIMARY KEY,
                camera_id TEXT,
                rule_id TEXT,
                timestamp REAL,
                severity TEXT,
                payload TEXT,
                retry_count INTEGER DEFAULT 0,
                queued_at REAL,
                last_attempt REAL,
                status TEXT DEFAULT 'pending'
            )
        ''')

        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_events_status ON events(status)
        ''')

        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_events_timestamp ON events(timestamp)
        ''')

        conn.commit()
        conn.close()

    def set_upload_handler(self, handler: Callable[[QueuedEvent], bool]):
        """
        Set the upload handler callback

        Args:
            handler: Function(event) -> bool, returns True on success
        """
        self._upload_handler = handler
        logger.info("Upload handler set")

    def enqueue(self,
               event_id: str,
               camera_id: str,
               rule_id: str,
               timestamp: float,
               severity: str,
               payload: Dict[str, Any]) -> bool:
        """
        Add event to queue

        Args:
            event_id: Unique event identifier
            camera_id: Camera that generated event
            rule_id: Rule that triggered
            timestamp: Event timestamp
            severity: Event severity
            payload: Event data payload

        Returns:
            True if event was queued successfully
        """
        # Check queue size
        current_size = self.get_queue_size()
        if current_size >= self.max_queue_size:
            self._stats['events_dropped'] += 1
            logger.warning(f"Queue full ({current_size}), dropping event: {event_id}")
            return False

        queued_event = QueuedEvent(
            id=event_id,
            camera_id=camera_id,
            rule_id=rule_id,
            timestamp=timestamp,
            severity=severity,
            payload=payload,
            queued_at=time.time()
        )

        # Persist to SQLite
        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()

            cursor.execute('''
                INSERT OR REPLACE INTO events
                (id, camera_id, rule_id, timestamp, severity, payload, retry_count, queued_at, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending')
            ''', (
                event_id, camera_id, rule_id, timestamp, severity,
                json.dumps(payload), 0, time.time()
            ))

            conn.commit()
            conn.close()

            self._stats['events_queued'] += 1
            logger.debug(f"Event queued: {event_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to queue event: {e}")
            return False

    def dequeue_batch(self, batch_size: int = 10) -> List[QueuedEvent]:
        """
        Get batch of events for upload

        Args:
            batch_size: Maximum events to return

        Returns:
            List of queued events
        """
        events = []

        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()

            # Get pending events, oldest first
            cursor.execute('''
                SELECT id, camera_id, rule_id, timestamp, severity, payload, retry_count, queued_at, last_attempt
                FROM events
                WHERE status = 'pending'
                ORDER BY timestamp ASC
                LIMIT ?
            ''', (batch_size,))

            rows = cursor.fetchall()
            conn.close()

            for row in rows:
                events.append(QueuedEvent(
                    id=row[0],
                    camera_id=row[1],
                    rule_id=row[2],
                    timestamp=row[3],
                    severity=row[4],
                    payload=json.loads(row[5]),
                    retry_count=row[6],
                    queued_at=row[7],
                    last_attempt=row[8]
                ))

        except Exception as e:
            logger.error(f"Failed to dequeue events: {e}")

        return events

    def mark_uploaded(self, event_id: str):
        """Mark event as successfully uploaded"""
        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()
            cursor.execute(
                "DELETE FROM events WHERE id = ?",
                (event_id,)
            )
            conn.commit()
            conn.close()

            self._stats['events_uploaded'] += 1
            logger.debug(f"Event uploaded: {event_id}")

        except Exception as e:
            logger.error(f"Failed to mark event uploaded: {e}")

    def mark_failed(self, event_id: str):
        """Mark event as failed, increment retry count"""
        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()

            # Get current retry count
            cursor.execute(
                "SELECT retry_count FROM events WHERE id = ?",
                (event_id,)
            )
            row = cursor.fetchone()

            if row:
                retry_count = row[0] + 1

                if retry_count >= self.max_retry_count:
                    # Max retries reached, mark as permanently failed
                    cursor.execute(
                        "UPDATE events SET status = 'failed', retry_count = ?, last_attempt = ? WHERE id = ?",
                        (retry_count, time.time(), event_id)
                    )
                    self._stats['events_failed'] += 1
                    logger.warning(f"Event permanently failed after {retry_count} retries: {event_id}")
                else:
                    # Update retry count
                    cursor.execute(
                        "UPDATE events SET retry_count = ?, last_attempt = ? WHERE id = ?",
                        (retry_count, time.time(), event_id)
                    )
                    self._stats['retries'] += 1

            conn.commit()
            conn.close()

        except Exception as e:
            logger.error(f"Failed to mark event failed: {e}")

    def get_queue_size(self) -> int:
        """Get number of pending events"""
        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM events WHERE status = 'pending'")
            count = cursor.fetchone()[0]
            conn.close()
            return count
        except:
            return 0

    def start_upload_worker(self, interval_seconds: float = 5.0):
        """
        Start background upload worker

        Args:
            interval_seconds: Interval between upload attempts
        """
        self._stop_event.clear()
        self._upload_thread = threading.Thread(
            target=self._upload_loop,
            args=(interval_seconds,),
            daemon=True
        )
        self._upload_thread.start()
        logger.info("Upload worker started")

    def stop_upload_worker(self):
        """Stop background upload worker"""
        self._stop_event.set()
        if self._upload_thread:
            self._upload_thread.join(timeout=5.0)
        logger.info("Upload worker stopped")

    def _upload_loop(self, interval: float):
        """Background upload loop"""
        while not self._stop_event.is_set():
            try:
                if self._upload_handler is None:
                    time.sleep(interval)
                    continue

                # Get batch of events
                events = self.dequeue_batch(batch_size=10)

                for event in events:
                    # Check if enough time has passed since last attempt
                    if event.last_attempt:
                        if time.time() - event.last_attempt < self.retry_delay_seconds:
                            continue

                    # Attempt upload
                    try:
                        success = self._upload_handler(event)
                        if success:
                            self.mark_uploaded(event.id)
                        else:
                            self.mark_failed(event.id)
                    except Exception as e:
                        logger.error(f"Upload handler error: {e}")
                        self.mark_failed(event.id)

                time.sleep(interval)

            except Exception as e:
                logger.error(f"Error in upload loop: {e}")
                time.sleep(interval)

    def cleanup_old_events(self, max_age_hours: float = 48.0):
        """Remove old failed events"""
        cutoff = time.time() - (max_age_hours * 3600)

        try:
            conn = sqlite3.connect(str(self.db_path))
            cursor = conn.cursor()
            cursor.execute(
                "DELETE FROM events WHERE status = 'failed' AND queued_at < ?",
                (cutoff,)
            )
            deleted = cursor.rowcount
            conn.commit()
            conn.close()

            if deleted > 0:
                logger.info(f"Cleaned up {deleted} old failed events")

        except Exception as e:
            logger.error(f"Failed to cleanup old events: {e}")

    def get_stats(self) -> Dict:
        """Get queue statistics"""
        return {
            **self._stats,
            'queue_size': self.get_queue_size(),
            'max_queue_size': self.max_queue_size,
            'max_retry_count': self.max_retry_count
        }

    def export_pending_events(self, output_path: str):
        """Export pending events to JSON file for backup"""
        events = self.dequeue_batch(batch_size=self.max_queue_size)
        with open(output_path, 'w') as f:
            json.dump([{
                'id': e.id,
                'camera_id': e.camera_id,
                'rule_id': e.rule_id,
                'timestamp': e.timestamp,
                'severity': e.severity,
                'payload': e.payload,
                'retry_count': e.retry_count,
                'queued_at': e.queued_at
            } for e in events], f, indent=2)
        logger.info(f"Exported {len(events)} events to {output_path}")


class ConnectivityMonitor:
    """
    Monitors connectivity to backend services
    """

    def __init__(self,
                 check_url: str = 'http://localhost:8000/health',
                 check_interval_seconds: float = 30.0,
                 timeout_seconds: float = 5.0):
        """
        Initialize connectivity monitor

        Args:
            check_url: URL to check for connectivity
            check_interval_seconds: Interval between checks
            timeout_seconds: Timeout for health check
        """
        self.check_url = check_url
        self.check_interval_seconds = check_interval_seconds
        self.timeout_seconds = timeout_seconds

        self._is_connected = False
        self._last_check = 0.0
        self._stop_event = threading.Event()
        self._monitor_thread: Optional[threading.Thread] = None

        # Callbacks
        self._on_connected: Optional[Callable] = None
        self._on_disconnected: Optional[Callable] = None

        logger.info(f"Connectivity monitor initialized: {check_url}")

    @property
    def is_connected(self) -> bool:
        """Check if currently connected"""
        return self._is_connected

    def set_callbacks(self,
                     on_connected: Optional[Callable] = None,
                     on_disconnected: Optional[Callable] = None):
        """Set connection state change callbacks"""
        self._on_connected = on_connected
        self._on_disconnected = on_disconnected

    def check_connectivity(self) -> bool:
        """
        Check connectivity to backend

        Returns:
            True if connected
        """
        try:
            import requests
            response = requests.get(self.check_url, timeout=self.timeout_seconds)
            connected = response.status_code == 200
        except:
            connected = False

        self._last_check = time.time()

        # Handle state change
        if connected != self._is_connected:
            self._is_connected = connected
            if connected:
                logger.info("Backend connectivity restored")
                if self._on_connected:
                    self._on_connected()
            else:
                logger.warning("Backend connectivity lost")
                if self._on_disconnected:
                    self._on_disconnected()

        return connected

    def start(self):
        """Start monitoring"""
        self._stop_event.clear()
        self._monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self._monitor_thread.start()
        logger.info("Connectivity monitoring started")

    def stop(self):
        """Stop monitoring"""
        self._stop_event.set()
        if self._monitor_thread:
            self._monitor_thread.join(timeout=5.0)

    def _monitor_loop(self):
        """Background monitoring loop"""
        while not self._stop_event.is_set():
            self.check_connectivity()
            self._stop_event.wait(self.check_interval_seconds)
