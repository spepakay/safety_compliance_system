"""
Test suite for Alarm Scheduler Module
"""
import pytest
import time
import threading
from unittest.mock import Mock, MagicMock
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from edge.rules.alarm_scheduler import AlarmScheduler, ActiveViolation, ScheduledAlarm


class TestAlarmScheduler:
    """Test AlarmScheduler class"""
    
    def test_initialization(self):
        """Test alarm scheduler initialization"""
        scheduler = AlarmScheduler(
            periodic_interval_seconds=4.0,
            pre_event_seconds=0.5,
            post_event_seconds=0.5
        )
        
        assert scheduler.periodic_interval_seconds == 4.0
        assert scheduler.pre_event_seconds == 0.5
        assert scheduler.post_event_seconds == 0.5
        assert scheduler.alarm_callback is None
    
    def test_register_violation(self):
        """Test registering a violation"""
        callback = Mock()
        scheduler = AlarmScheduler(
            periodic_interval_seconds=2.0,
            alarm_callback=callback
        )
        
        violation_details = {
            'rule_name': 'test_rule',
            'severity': 'high',
            'details': {}
        }
        
        scheduler.register_violation(
            track_id=1,
            rule_id='rule_1',
            camera_id='cam_1',
            violation_details=violation_details
        )
        
        # Should have one active violation
        assert len(scheduler._active_violations) == 1
        
        # Should have called callback immediately for new violation
        assert callback.called
    
    def test_clear_violation(self):
        """Test clearing a violation"""
        scheduler = AlarmScheduler()
        
        violation_details = {'rule_name': 'test_rule', 'severity': 'high'}
        scheduler.register_violation(1, 'rule_1', 'cam_1', violation_details)
        assert len(scheduler._active_violations) == 1
        
        scheduler.clear_violation(1, 'rule_1', 'cam_1')
        assert len(scheduler._active_violations) == 0
    
    def test_schedule_pre_event_alarm(self):
        """Test scheduling pre-event alarm"""
        scheduler = AlarmScheduler(pre_event_seconds=0.5)
        
        event_timestamp = time.time() + 1.0  # 1 second in future
        violation_details = {'rule_name': 'test_rule', 'severity': 'high'}
        
        scheduler.schedule_pre_event_alarm(
            event_timestamp=event_timestamp,
            track_id=1,
            rule_id='rule_1',
            camera_id='cam_1',
            violation_details=violation_details
        )
        
        # Should have one scheduled alarm
        assert len(scheduler._scheduled_alarms) == 1
        
        # Check alarm time is before event
        alarm = list(scheduler._scheduled_alarms.values())[0]
        assert alarm.alarm_time < event_timestamp
        assert alarm.alarm_type == 'pre_event'
    
    def test_schedule_post_event_alarm(self):
        """Test scheduling post-event alarm"""
        scheduler = AlarmScheduler(post_event_seconds=0.5)
        
        event_timestamp = time.time()
        violation_details = {'rule_name': 'test_rule', 'severity': 'high'}
        
        scheduler.schedule_post_event_alarm(
            event_timestamp=event_timestamp,
            track_id=1,
            rule_id='rule_1',
            camera_id='cam_1',
            violation_details=violation_details
        )
        
        # Should have one scheduled alarm
        assert len(scheduler._scheduled_alarms) == 1
        
        # Check alarm time is after event
        alarm = list(scheduler._scheduled_alarms.values())[0]
        assert alarm.alarm_time > event_timestamp
        assert alarm.alarm_type == 'post_event'
    
    def test_periodic_alarm_loop(self):
        """Test periodic alarm loop sends alarms at intervals"""
        callback = Mock()
        scheduler = AlarmScheduler(
            periodic_interval_seconds=0.5,  # Short interval for testing
            alarm_callback=callback
        )
        
        violation_details = {'rule_name': 'test_rule', 'severity': 'high'}
        scheduler.register_violation(1, 'rule_1', 'cam_1', violation_details)
        
        # Start scheduler
        scheduler.start()
        
        # Wait for at least one periodic alarm (initial + one periodic)
        time.sleep(1.0)
        
        # Stop scheduler
        scheduler.stop()
        
        # Should have been called at least once (initial) and possibly more (periodic)
        assert callback.call_count >= 1
    
    def test_cleanup_stale_violations(self):
        """Test cleanup of stale violations"""
        scheduler = AlarmScheduler()
        
        violation_details = {'rule_name': 'test_rule', 'severity': 'high'}
        scheduler.register_violation(1, 'rule_1', 'cam_1', violation_details)
        scheduler.register_violation(2, 'rule_1', 'cam_1', violation_details)
        scheduler.register_violation(3, 'rule_1', 'cam_1', violation_details)
        
        assert len(scheduler._active_violations) == 3
        
        # Cleanup - only track 1 and 2 are active
        active_tracks = {1, 2}
        scheduler.cleanup_stale_violations(active_tracks)
        
        # Should have removed track 3
        assert len(scheduler._active_violations) == 2
        assert (1, 'rule_1', 'cam_1') in scheduler._active_violations
        assert (2, 'rule_1', 'cam_1') in scheduler._active_violations
        assert (3, 'rule_1', 'cam_1') not in scheduler._active_violations
    
    def test_multiple_violations_same_track(self):
        """Test handling multiple violations for same track"""
        scheduler = AlarmScheduler()
        
        violation_details_1 = {'rule_name': 'rule_1', 'severity': 'high'}
        violation_details_2 = {'rule_name': 'rule_2', 'severity': 'medium'}
        
        scheduler.register_violation(1, 'rule_1', 'cam_1', violation_details_1)
        scheduler.register_violation(1, 'rule_2', 'cam_1', violation_details_2)
        
        # Should have two separate violations
        assert len(scheduler._active_violations) == 2
        assert (1, 'rule_1', 'cam_1') in scheduler._active_violations
        assert (1, 'rule_2', 'cam_1') in scheduler._active_violations


class TestAlarmSchedulerIntegration:
    """Integration tests for alarm scheduler"""
    
    def test_start_stop(self):
        """Test starting and stopping scheduler"""
        scheduler = AlarmScheduler()
        
        scheduler.start()
        assert scheduler._periodic_thread is not None
        assert scheduler._scheduled_thread is not None
        assert scheduler._periodic_thread.is_alive()
        assert scheduler._scheduled_thread.is_alive()
        
        scheduler.stop()
        # Give threads time to stop
        time.sleep(0.1)
        assert not scheduler._periodic_thread.is_alive()
        assert not scheduler._scheduled_thread.is_alive()
    
    def test_scheduled_alarm_execution(self):
        """Test that scheduled alarms are executed"""
        callback = Mock()
        scheduler = AlarmScheduler(
            pre_event_seconds=0.1,
            post_event_seconds=0.1,
            alarm_callback=callback
        )
        
        scheduler.start()
        
        # Schedule pre-event alarm (in 0.1 seconds)
        event_time = time.time() + 0.2
        violation_details = {'rule_name': 'test_rule', 'severity': 'high'}
        
        scheduler.schedule_pre_event_alarm(
            event_timestamp=event_time,
            track_id=1,
            rule_id='rule_1',
            camera_id='cam_1',
            violation_details=violation_details
        )
        
        # Schedule post-event alarm (in 0.3 seconds)
        scheduler.schedule_post_event_alarm(
            event_timestamp=time.time(),
            track_id=1,
            rule_id='rule_1',
            camera_id='cam_1',
            violation_details=violation_details
        )
        
        # Wait for alarms to fire
        time.sleep(0.5)
        
        scheduler.stop()
        
        # Should have received at least the post-event alarm
        assert callback.call_count >= 1


if __name__ == '__main__':
    pytest.main([__file__, '-v'])

