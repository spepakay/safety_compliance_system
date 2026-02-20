#!/usr/bin/env python3
"""
Quick Test Script for Alarm Scheduler
Run this to verify alarm scheduler is working correctly
"""
import sys
import time
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from edge.rules.alarm_scheduler import AlarmScheduler

def main():
    print("=" * 60)
    print("Alarm Scheduler Quick Test")
    print("=" * 60)
    
    # Track alarms
    alarms_received = []
    
    def alarm_callback(track_id, rule_id, camera_id, violation_details, alarm_type):
        """Callback to track alarms"""
        timestamp = time.time()
        alarm_info = {
            'type': alarm_type,
            'timestamp': timestamp,
            'track_id': track_id,
            'rule_id': rule_id
        }
        alarms_received.append(alarm_info)
        print(f"  ✓ [{len(alarms_received)}] {alarm_type.upper()} alarm - track_id={track_id}, rule_id={rule_id}")
    
    # Test 1: Initialization
    print("\n[Test 1] Initialization...")
    try:
        scheduler = AlarmScheduler(
            periodic_interval_seconds=2.0,  # 2 seconds for quick test
            pre_event_seconds=0.5,
            post_event_seconds=0.5,
            alarm_callback=alarm_callback
        )
        print("  ✓ Alarm scheduler initialized successfully")
    except Exception as e:
        print(f"  ✗ Initialization failed: {e}")
        return False
    
    # Test 2: Register violation and periodic alarms
    print("\n[Test 2] Periodic Alarms (waiting 6 seconds)...")
    violation_details = {
        'rule_name': 'test_rule',
        'severity': 'high',
        'details': {}
    }
    
    scheduler.register_violation(
        track_id=1,
        rule_id='test_rule_1',
        camera_id='cam_1',
        violation_details=violation_details
    )
    print("  ✓ Violation registered")
    
    scheduler.start()
    print("  ✓ Alarm scheduler started")
    
    # Wait for periodic alarms
    time.sleep(6)
    
    periodic_count = sum(1 for a in alarms_received if a['type'] == 'periodic')
    print(f"  ✓ Received {periodic_count} periodic alarms (expected ~3)")
    
    # Test 3: Pre/Post-event alarms
    print("\n[Test 3] Pre/Post-Event Alarms...")
    
    # Schedule pre-event alarm (event in 1 second)
    event_time = time.time() + 1.0
    scheduler.schedule_pre_event_alarm(
        event_timestamp=event_time,
        track_id=2,
        rule_id='test_rule_2',
        camera_id='cam_1',
        violation_details=violation_details
    )
    print("  ✓ Pre-event alarm scheduled")
    
    # Schedule post-event alarm (event now)
    current_time = time.time()
    scheduler.schedule_post_event_alarm(
        event_timestamp=current_time,
        track_id=3,
        rule_id='test_rule_3',
        camera_id='cam_1',
        violation_details=violation_details
    )
    print("  ✓ Post-event alarm scheduled")
    
    # Wait for alarms
    time.sleep(1.5)
    
    pre_count = sum(1 for a in alarms_received if a['type'] == 'pre_event')
    post_count = sum(1 for a in alarms_received if a['type'] == 'post_event')
    print(f"  ✓ Received {pre_count} pre-event alarms, {post_count} post-event alarms")
    
    # Test 4: Cleanup
    print("\n[Test 4] Cleanup...")
    scheduler.cleanup_stale_violations({1})  # Only track 1 is active
    print("  ✓ Cleanup completed")
    
    # Stop scheduler
    scheduler.stop()
    print("  ✓ Alarm scheduler stopped")
    
    # Summary
    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60)
    print(f"Total alarms received: {len(alarms_received)}")
    print(f"  - Periodic: {periodic_count}")
    print(f"  - Pre-event: {pre_count}")
    print(f"  - Post-event: {post_count}")
    
    # Check results
    success = (
        periodic_count >= 2 and  # At least 2 periodic alarms
        pre_count >= 1 and       # At least 1 pre-event alarm
        post_count >= 1         # At least 1 post-event alarm
    )
    
    if success:
        print("\n✅ All tests passed!")
        return True
    else:
        print("\n⚠️  Some tests may have issues. Check the output above.")
        return False

if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)

