"""
Cooldown Manager Module
Manages cooldowns for alerts to prevent alert spam
"""
import logging
import time
from typing import Dict, Optional, Tuple, Set
from dataclasses import dataclass
from collections import defaultdict
import threading

logger = logging.getLogger(__name__)


@dataclass
class CooldownEntry:
    """A cooldown entry"""
    start_time: float
    duration_seconds: float
    alert_count: int = 1

    @property
    def expires_at(self) -> float:
        return self.start_time + self.duration_seconds

    @property
    def is_expired(self) -> bool:
        return time.time() > self.expires_at

    @property
    def remaining_seconds(self) -> float:
        return max(0, self.expires_at - time.time())


class CooldownManager:
    """
    Manages cooldowns for track_id + rule_id combinations
    Prevents alert spam by requiring a cooldown period between alerts
    """

    def __init__(self,
                 default_cooldown_seconds: float = 300.0,
                 cleanup_interval_seconds: float = 60.0,
                 enable_auto_cleanup: bool = True):
        """
        Initialize cooldown manager

        Args:
            default_cooldown_seconds: Default cooldown duration (5 minutes)
            cleanup_interval_seconds: How often to clean up expired entries
            enable_auto_cleanup: Whether to enable automatic cleanup thread
        """
        self.default_cooldown_seconds = default_cooldown_seconds
        self.cleanup_interval_seconds = cleanup_interval_seconds

        # Cooldowns indexed by (track_id, rule_id)
        self._cooldowns: Dict[Tuple[int, str], CooldownEntry] = {}

        # Rule-specific cooldown durations
        self._rule_cooldowns: Dict[str, float] = {}

        # Lock for thread safety
        self._lock = threading.Lock()

        # Statistics
        self._stats = {
            'alerts_suppressed': 0,
            'alerts_allowed': 0,
            'cooldowns_created': 0,
            'cooldowns_expired': 0
        }

        # Start cleanup thread if enabled
        self._cleanup_thread = None
        self._stop_cleanup = threading.Event()
        if enable_auto_cleanup:
            self._start_cleanup_thread()

        logger.info(f"Cooldown manager initialized (default={default_cooldown_seconds}s)")

    def _start_cleanup_thread(self):
        """Start background cleanup thread"""
        self._stop_cleanup.clear()
        self._cleanup_thread = threading.Thread(target=self._cleanup_loop, daemon=True)
        self._cleanup_thread.start()

    def _cleanup_loop(self):
        """Background cleanup loop"""
        while not self._stop_cleanup.wait(self.cleanup_interval_seconds):
            self.cleanup_expired()

    def stop(self):
        """Stop the cleanup thread"""
        self._stop_cleanup.set()
        if self._cleanup_thread:
            self._cleanup_thread.join(timeout=5.0)

    def set_rule_cooldown(self, rule_id: str, cooldown_seconds: float):
        """
        Set custom cooldown duration for a specific rule

        Args:
            rule_id: Rule identifier
            cooldown_seconds: Cooldown duration in seconds
        """
        with self._lock:
            self._rule_cooldowns[rule_id] = cooldown_seconds
        logger.debug(f"Cooldown set for rule {rule_id}: {cooldown_seconds}s")

    def get_cooldown_duration(self, rule_id: str) -> float:
        """Get cooldown duration for a rule"""
        return self._rule_cooldowns.get(rule_id, self.default_cooldown_seconds)

    def check_and_start_cooldown(self,
                                 track_id: int,
                                 rule_id: str,
                                 cooldown_seconds: Optional[float] = None) -> bool:
        """
        Check if alert is allowed and start cooldown if it is

        Args:
            track_id: Object track ID
            rule_id: Rule identifier
            cooldown_seconds: Optional override for cooldown duration

        Returns:
            True if alert is allowed (not in cooldown), False if suppressed
        """
        import threading
        key = (track_id, rule_id)

        if cooldown_seconds is None:
            cooldown_seconds = self.get_cooldown_duration(rule_id)

        logger.info(f"[COOLDOWN] check_and_start_cooldown() called: track_id={track_id}, rule_id={rule_id}, thread={threading.current_thread().name}")
        logger.info(f"[COOLDOWN] About to acquire lock for track_id={track_id}, rule_id={rule_id}")
        lock_start = time.time()
        
        # Use timeout to detect deadlock
        lock_acquired = self._lock.acquire(timeout=1.0)
        if not lock_acquired:
            lock_time = time.time() - lock_start
            logger.error(f"[COOLDOWN] FAILED to acquire lock after {lock_time:.3f}s for track_id={track_id}, rule_id={rule_id} - possible deadlock!")
            return True  # Allow the alert if we can't check cooldown (fail open)
        
        try:
            lock_time = time.time() - lock_start
            if lock_time > 0.01:
                logger.warning(f"[COOLDOWN] Lock acquisition took {lock_time*1000:.2f}ms for track_id={track_id}, rule_id={rule_id}")
            
            logger.info(f"[COOLDOWN] Lock acquired, checking cooldown for track_id={track_id}, rule_id={rule_id}")
            entry = self._cooldowns.get(key)

            # Check if existing cooldown is still active
            if entry is not None and not entry.is_expired:
                entry.alert_count += 1
                self._stats['alerts_suppressed'] += 1
                logger.info(f"[COOLDOWN] Cooldown active for track_id={track_id}, rule_id={rule_id}, returning False")
                return False

            # Start new cooldown
            logger.info(f"[COOLDOWN] Starting new cooldown for track_id={track_id}, rule_id={rule_id}, duration={cooldown_seconds}s")
            self._cooldowns[key] = CooldownEntry(
                start_time=time.time(),
                duration_seconds=cooldown_seconds
            )
            self._stats['alerts_allowed'] += 1
            self._stats['cooldowns_created'] += 1
            logger.info(f"[COOLDOWN] Cooldown started, returning True for track_id={track_id}, rule_id={rule_id}")

            return True
        finally:
            self._lock.release()
            logger.info(f"[COOLDOWN] Lock released for track_id={track_id}, rule_id={rule_id}")

    def is_in_cooldown(self, track_id: int, rule_id: str) -> bool:
        """
        Check if a track_id + rule_id combination is currently in cooldown

        Args:
            track_id: Object track ID
            rule_id: Rule identifier

        Returns:
            True if in cooldown
        """
        key = (track_id, rule_id)

        with self._lock:
            entry = self._cooldowns.get(key)
            if entry is None:
                return False
            return not entry.is_expired

    def get_remaining_cooldown(self, track_id: int, rule_id: str) -> float:
        """
        Get remaining cooldown time in seconds

        Args:
            track_id: Object track ID
            rule_id: Rule identifier

        Returns:
            Remaining seconds (0 if not in cooldown)
        """
        key = (track_id, rule_id)

        with self._lock:
            entry = self._cooldowns.get(key)
            if entry is None:
                return 0.0
            return entry.remaining_seconds

    def reset_cooldown(self, track_id: int, rule_id: str):
        """
        Reset (remove) a cooldown

        Args:
            track_id: Object track ID
            rule_id: Rule identifier
        """
        key = (track_id, rule_id)

        with self._lock:
            if key in self._cooldowns:
                del self._cooldowns[key]
                logger.debug(f"Cooldown reset: track={track_id}, rule={rule_id}")

    def reset_track_cooldowns(self, track_id: int):
        """Reset all cooldowns for a track ID"""
        with self._lock:
            keys_to_remove = [k for k in self._cooldowns if k[0] == track_id]
            for key in keys_to_remove:
                del self._cooldowns[key]
            if keys_to_remove:
                logger.debug(f"Reset {len(keys_to_remove)} cooldowns for track {track_id}")

    def reset_rule_cooldowns(self, rule_id: str):
        """Reset all cooldowns for a rule ID"""
        with self._lock:
            keys_to_remove = [k for k in self._cooldowns if k[1] == rule_id]
            for key in keys_to_remove:
                del self._cooldowns[key]
            if keys_to_remove:
                logger.debug(f"Reset {len(keys_to_remove)} cooldowns for rule {rule_id}")

    def cleanup_expired(self) -> int:
        """
        Remove expired cooldown entries

        Returns:
            Number of entries removed
        """
        with self._lock:
            current_time = time.time()
            expired_keys = [
                k for k, v in self._cooldowns.items()
                if current_time > v.expires_at
            ]

            for key in expired_keys:
                del self._cooldowns[key]

            if expired_keys:
                self._stats['cooldowns_expired'] += len(expired_keys)
                logger.debug(f"Cleaned up {len(expired_keys)} expired cooldowns")

            return len(expired_keys)

    def cleanup_stale_tracks(self, active_track_ids: Set[int]):
        """
        Remove cooldowns for tracks that no longer exist

        Args:
            active_track_ids: Set of currently active track IDs
        """
        with self._lock:
            stale_keys = [k for k in self._cooldowns if k[0] not in active_track_ids]
            for key in stale_keys:
                del self._cooldowns[key]

            if stale_keys:
                logger.debug(f"Cleaned up {len(stale_keys)} cooldowns for stale tracks")

    def get_active_cooldowns(self) -> Dict[Tuple[int, str], CooldownEntry]:
        """Get all active (non-expired) cooldowns"""
        with self._lock:
            return {
                k: v for k, v in self._cooldowns.items()
                if not v.is_expired
            }

    def get_cooldown_count(self) -> int:
        """Get count of active cooldowns"""
        return len(self.get_active_cooldowns())

    def get_stats(self) -> Dict:
        """Get cooldown statistics"""
        with self._lock:
            stats = self._stats.copy()
            # Calculate active_cooldowns directly to avoid deadlock (don't call get_active_cooldowns which also needs the lock)
            stats['active_cooldowns'] = len([v for v in self._cooldowns.values() if not v.is_expired])
            stats['total_cooldowns'] = len(self._cooldowns)

            # Calculate suppression rate
            total = stats['alerts_suppressed'] + stats['alerts_allowed']
            stats['suppression_rate'] = stats['alerts_suppressed'] / total if total > 0 else 0.0

            return stats

    def reset_stats(self):
        """Reset statistics"""
        with self._lock:
            self._stats = {
                'alerts_suppressed': 0,
                'alerts_allowed': 0,
                'cooldowns_created': 0,
                'cooldowns_expired': 0
            }

    def to_dict(self) -> Dict:
        """Export cooldown state to dictionary"""
        with self._lock:
            return {
                'default_cooldown_seconds': self.default_cooldown_seconds,
                'rule_cooldowns': self._rule_cooldowns.copy(),
                'active_cooldowns': [
                    {
                        'track_id': k[0],
                        'rule_id': k[1],
                        'remaining_seconds': v.remaining_seconds,
                        'alert_count': v.alert_count
                    }
                    for k, v in self._cooldowns.items()
                    if not v.is_expired
                ],
                'stats': self.get_stats()
            }

    @classmethod
    def from_dict(cls, data: Dict) -> 'CooldownManager':
        """Create cooldown manager from dictionary"""
        manager = cls(
            default_cooldown_seconds=data.get('default_cooldown_seconds', 300.0),
            enable_auto_cleanup=True
        )

        # Restore rule-specific cooldowns
        for rule_id, duration in data.get('rule_cooldowns', {}).items():
            manager.set_rule_cooldown(rule_id, duration)

        return manager


class HierarchicalCooldownManager:
    """
    Hierarchical cooldown manager with multiple levels:
    - Global (camera-level)
    - Zone-level
    - Track-level (per object)
    """

    def __init__(self,
                 global_cooldown_seconds: float = 60.0,
                 zone_cooldown_seconds: float = 120.0,
                 track_cooldown_seconds: float = 300.0):
        """
        Initialize hierarchical cooldown manager

        Args:
            global_cooldown_seconds: Camera-level cooldown
            zone_cooldown_seconds: Zone-level cooldown
            track_cooldown_seconds: Track-level cooldown
        """
        self.global_manager = CooldownManager(
            default_cooldown_seconds=global_cooldown_seconds,
            enable_auto_cleanup=False
        )
        self.zone_manager = CooldownManager(
            default_cooldown_seconds=zone_cooldown_seconds,
            enable_auto_cleanup=False
        )
        self.track_manager = CooldownManager(
            default_cooldown_seconds=track_cooldown_seconds,
            enable_auto_cleanup=True  # Only one cleanup thread
        )

    def check_all_levels(self,
                        camera_id: str,
                        zone_id: Optional[str],
                        track_id: int,
                        rule_id: str) -> bool:
        """
        Check all cooldown levels

        Args:
            camera_id: Camera identifier
            zone_id: Zone identifier (optional)
            track_id: Track identifier
            rule_id: Rule identifier

        Returns:
            True if alert is allowed at all levels
        """
        # Check global (camera) level
        if not self.global_manager.check_and_start_cooldown(
            track_id=hash(camera_id) % 10000,  # Use camera hash as pseudo track_id
            rule_id=f"global_{rule_id}"
        ):
            return False

        # Check zone level if zone specified
        if zone_id:
            if not self.zone_manager.check_and_start_cooldown(
                track_id=hash(zone_id) % 10000,
                rule_id=f"zone_{rule_id}"
            ):
                return False

        # Check track level
        return self.track_manager.check_and_start_cooldown(track_id, rule_id)

    def stop(self):
        """Stop all cleanup threads"""
        self.global_manager.stop()
        self.zone_manager.stop()
        self.track_manager.stop()

    def get_combined_stats(self) -> Dict:
        """Get combined statistics from all levels"""
        return {
            'global': self.global_manager.get_stats(),
            'zone': self.zone_manager.get_stats(),
            'track': self.track_manager.get_stats()
        }
