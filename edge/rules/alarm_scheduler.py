"""
Alarm Scheduler Module
Manages periodic alarms for active violations and pre/post-event alarms
"""
import logging
import time
import threading
from typing import Dict, Optional, Tuple, Set
from dataclasses import dataclass
from collections import defaultdict

logger = logging.getLogger(__name__)


@dataclass
class ActiveViolation:
    """Represents an active violation for a person"""
    track_id: int
    rule_id: str
    camera_id: str
    start_time: float
    last_alarm_time: float
    violation_details: dict


@dataclass
class ScheduledAlarm:
    """Represents a scheduled alarm"""
    alarm_time: float
    track_id: int
    rule_id: str
    camera_id: str
    violation_details: dict
    alarm_type: str  # 'periodic', 'pre_event', 'post_event'


class AlarmScheduler:
    """
    Manages periodic alarms for active violations and pre/post-event alarms
    
    Features:
    - Sends alarms every N seconds (configurable) while a person is in violation
    - Sends alarms 500ms before an event (configurable)
    - Sends alarms 500ms after an event (configurable)
    """
    
    def __init__(self,
                 periodic_interval_seconds: float = 4.0,
                 pre_event_seconds: float = 0.5,
                 post_event_seconds: float = 0.5,
                 alarm_callback=None):
        """
        Initialize alarm scheduler
        
        Args:
            periodic_interval_seconds: Interval between periodic alarms (default: 4.0)
            pre_event_seconds: Seconds before event to send alarm (default: 0.5)
            post_event_seconds: Seconds after event to send alarm (default: 0.5)
            alarm_callback: Callback function to send alarms: callback(track_id, rule_id, camera_id, violation_details, alarm_type)
        """
        self.periodic_interval_seconds = periodic_interval_seconds
        self.pre_event_seconds = pre_event_seconds
        self.post_event_seconds = post_event_seconds
        self.alarm_callback = alarm_callback
        
        # Track active violations by (track_id, rule_id, camera_id)
        self._active_violations: Dict[Tuple[int, str, str], ActiveViolation] = {}
        
        # Scheduled alarms (pre/post-event)
        self._scheduled_alarms: Dict[str, ScheduledAlarm] = {}
        
        # Lock for thread safety
        self._lock = threading.Lock()
        
        # Background thread for periodic alarms
        self._periodic_thread = None
        self._stop_event = threading.Event()
        
        # Background thread for scheduled alarms
        self._scheduled_thread = None
        
        logger.info(f"Alarm scheduler initialized: periodic={periodic_interval_seconds}s, "
                   f"pre_event={pre_event_seconds}s, post_event={post_event_seconds}s")
    
    def start(self):
        """Start background threads"""
        self._stop_event.clear()
        
        # Start periodic alarm thread
        self._periodic_thread = threading.Thread(
            target=self._periodic_alarm_loop,
            daemon=True
        )
        self._periodic_thread.start()
        
        # Start scheduled alarm thread
        self._scheduled_thread = threading.Thread(
            target=self._scheduled_alarm_loop,
            daemon=True
        )
        self._scheduled_thread.start()
        
        logger.info("Alarm scheduler threads started")
    
    def stop(self):
        """Stop background threads"""
        self._stop_event.set()
        if self._periodic_thread:
            self._periodic_thread.join(timeout=2.0)
        if self._scheduled_thread:
            self._scheduled_thread.join(timeout=2.0)
        logger.info("Alarm scheduler stopped")
    
    def register_violation(self,
                          track_id: int,
                          rule_id: str,
                          camera_id: str,
                          violation_details: dict):
        """
        Register an active violation (called when violation is detected)
        
        Args:
            track_id: Person track ID
            rule_id: Rule ID that was violated
            camera_id: Camera identifier
            violation_details: Details about the violation
        """
        if self._stop_event.is_set():
            return

        key = (track_id, rule_id, camera_id)
        current_time = time.time()

        with self._lock:
            if key not in self._active_violations:
                # New violation - create entry
                self._active_violations[key] = ActiveViolation(
                    track_id=track_id,
                    rule_id=rule_id,
                    camera_id=camera_id,
                    start_time=current_time,
                    last_alarm_time=current_time,  # Send first alarm immediately
                    violation_details=violation_details
                )
                logger.debug(f"Registered new violation: track_id={track_id}, rule_id={rule_id}, camera_id={camera_id}")
                
                # Send immediate alarm for new violation
                if self.alarm_callback:
                    try:
                        self.alarm_callback(
                            track_id=track_id,
                            rule_id=rule_id,
                            camera_id=camera_id,
                            violation_details=violation_details,
                            alarm_type='periodic'
                        )
                    except Exception as e:
                        logger.error(f"Error in alarm callback: {e}")
            else:
                # Update existing violation
                self._active_violations[key].violation_details = violation_details
                logger.debug(f"Updated violation: track_id={track_id}, rule_id={rule_id}, camera_id={camera_id}")
    
    def clear_violation(self,
                       track_id: int,
                       rule_id: str,
                       camera_id: str):
        """
        Clear an active violation (called when violation is resolved)
        
        Args:
            track_id: Person track ID
            rule_id: Rule ID
            camera_id: Camera identifier
        """
        key = (track_id, rule_id, camera_id)
        
        with self._lock:
            if key in self._active_violations:
                del self._active_violations[key]
                logger.debug(f"Cleared violation: track_id={track_id}, rule_id={rule_id}, camera_id={camera_id}")
    
    def clear_camera(self, camera_id: str):
        """
        Remove all active violations and scheduled alarms for a camera.
        Call this when a camera is stopped to prevent stale periodic alarms.
        """
        with self._lock:
            violation_keys = [k for k in self._active_violations if k[2] == camera_id]
            for key in violation_keys:
                del self._active_violations[key]

            alarm_ids = [aid for aid, a in self._scheduled_alarms.items() if a.camera_id == camera_id]
            for aid in alarm_ids:
                del self._scheduled_alarms[aid]

        if violation_keys or alarm_ids:
            logger.info(f"[ALARM] Cleared {len(violation_keys)} violations and "
                        f"{len(alarm_ids)} scheduled alarms for camera {camera_id}")

    def schedule_pre_event_alarm(self,
                                 event_timestamp: float,
                                 track_id: int,
                                 rule_id: str,
                                 camera_id: str,
                                 violation_details: dict):
        """
        Schedule an alarm to be sent before an event
        
        Args:
            event_timestamp: Timestamp of the event
            track_id: Person track ID
            rule_id: Rule ID
            camera_id: Camera identifier
            violation_details: Details about the violation
        """
        alarm_time = event_timestamp - self.pre_event_seconds
        alarm_id = f"pre_{track_id}_{rule_id}_{camera_id}_{event_timestamp}"
        
        with self._lock:
            self._scheduled_alarms[alarm_id] = ScheduledAlarm(
                alarm_time=alarm_time,
                track_id=track_id,
                rule_id=rule_id,
                camera_id=camera_id,
                violation_details=violation_details,
                alarm_type='pre_event'
            )
        
        logger.debug(f"Scheduled pre-event alarm: {alarm_id} at {alarm_time} (event at {event_timestamp})")
    
    def schedule_post_event_alarm(self,
                                 event_timestamp: float,
                                 track_id: int,
                                 rule_id: str,
                                 camera_id: str,
                                 violation_details: dict):
        """
        Schedule an alarm to be sent after an event
        
        Args:
            event_timestamp: Timestamp of the event
            track_id: Person track ID
            rule_id: Rule ID
            camera_id: Camera identifier
            violation_details: Details about the violation
        """
        alarm_time = event_timestamp + self.post_event_seconds
        alarm_id = f"post_{track_id}_{rule_id}_{camera_id}_{event_timestamp}"
        
        with self._lock:
            self._scheduled_alarms[alarm_id] = ScheduledAlarm(
                alarm_time=alarm_time,
                track_id=track_id,
                rule_id=rule_id,
                camera_id=camera_id,
                violation_details=violation_details,
                alarm_type='post_event'
            )
        
        logger.debug(f"Scheduled post-event alarm: {alarm_id} at {alarm_time} (event at {event_timestamp})")
    
    def _periodic_alarm_loop(self):
        """Background thread for periodic alarms"""
        check_interval = min(0.1, self.periodic_interval_seconds / 10.0)  # Check 10x per interval
        
        while not self._stop_event.is_set():
            try:
                current_time = time.time()
                alarms_to_send = []
                
                with self._lock:
                    for key, violation in list(self._active_violations.items()):
                        time_since_last = current_time - violation.last_alarm_time
                        if time_since_last >= self.periodic_interval_seconds:
                            alarms_to_send.append(violation)
                            violation.last_alarm_time = current_time
                
                # Send alarms outside the lock
                for violation in alarms_to_send:
                    if self.alarm_callback:
                        try:
                            self.alarm_callback(
                                track_id=violation.track_id,
                                rule_id=violation.rule_id,
                                camera_id=violation.camera_id,
                                violation_details=violation.violation_details,
                                alarm_type='periodic'
                            )
                        except Exception as e:
                            logger.error(f"Error in periodic alarm callback: {e}")
                
                # Sleep until next check
                self._stop_event.wait(check_interval)
                
            except Exception as e:
                logger.error(f"Error in periodic alarm loop: {e}")
                self._stop_event.wait(check_interval)
    
    def _scheduled_alarm_loop(self):
        """Background thread for scheduled alarms (pre/post-event)"""
        check_interval = 0.05  # Check every 50ms
        
        while not self._stop_event.is_set():
            try:
                current_time = time.time()
                alarms_to_send = []
                alarms_to_remove = []
                
                with self._lock:
                    for alarm_id, alarm in list(self._scheduled_alarms.items()):
                        if current_time >= alarm.alarm_time:
                            alarms_to_send.append(alarm)
                            alarms_to_remove.append(alarm_id)
                
                # Remove sent alarms
                for alarm_id in alarms_to_remove:
                    with self._lock:
                        if alarm_id in self._scheduled_alarms:
                            del self._scheduled_alarms[alarm_id]
                
                # Send alarms outside the lock
                for alarm in alarms_to_send:
                    if self.alarm_callback:
                        try:
                            self.alarm_callback(
                                track_id=alarm.track_id,
                                rule_id=alarm.rule_id,
                                camera_id=alarm.camera_id,
                                violation_details=alarm.violation_details,
                                alarm_type=alarm.alarm_type
                            )
                        except Exception as e:
                            logger.error(f"Error in scheduled alarm callback: {e}")
                
                # Sleep until next check
                self._stop_event.wait(check_interval)
                
            except Exception as e:
                logger.error(f"Error in scheduled alarm loop: {e}")
                self._stop_event.wait(check_interval)
    
    def cleanup_stale_violations(self, camera_id: str, active_track_ids: Set[int]):
        """
        Clean up violations for tracks that are no longer active on a specific camera.

        Args:
            camera_id: Only violations belonging to this camera are considered.
            active_track_ids: Track IDs currently active on that camera. Violations
                whose track_id is absent from this set are removed.
        """
        with self._lock:
            keys_to_remove = []
            for key, violation in self._active_violations.items():
                if violation.camera_id == camera_id and violation.track_id not in active_track_ids:
                    keys_to_remove.append(key)

            for key in keys_to_remove:
                del self._active_violations[key]
                logger.debug(f"Cleaned up stale violation: {key}")

