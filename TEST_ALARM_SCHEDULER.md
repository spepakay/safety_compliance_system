# Testing Guide for Alarm Scheduler

This guide explains how to test the alarm scheduler functionality that sends periodic alarms and pre/post-event alarms.

## Quick Test (5 minutes)

### 1. Run Unit Tests

```bash
# Run alarm scheduler unit tests
pytest tests/test_alarm_scheduler.py -v

# Run with coverage
pytest tests/test_alarm_scheduler.py --cov=edge.rules.alarm_scheduler --cov-report=term-missing
```

**Expected Output:**
```
test_alarm_scheduler.py::TestAlarmScheduler::test_initialization PASSED
test_alarm_scheduler.py::TestAlarmScheduler::test_register_violation PASSED
test_alarm_scheduler.py::TestAlarmScheduler::test_clear_violation PASSED
...
```

### 2. Test Import

```bash
# Verify alarm scheduler can be imported
python -c "from edge.rules.alarm_scheduler import AlarmScheduler; print('✅ Alarm scheduler imported successfully')"
```

---

## Manual Testing (15 minutes)

### Test 1: Verify Alarm Scheduler Initialization

Create a test script:

```bash
cat > test_alarm_init.py << 'EOF'
#!/usr/bin/env python3
"""Test alarm scheduler initialization"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from edge.rules.alarm_scheduler import AlarmScheduler

# Test initialization
scheduler = AlarmScheduler(
    periodic_interval_seconds=4.0,
    pre_event_seconds=0.5,
    post_event_seconds=0.5
)

print("✅ Alarm scheduler initialized successfully")
print(f"   Periodic interval: {scheduler.periodic_interval_seconds}s")
print(f"   Pre-event delay: {scheduler.pre_event_seconds}s")
print(f"   Post-event delay: {scheduler.post_event_seconds}s")
EOF

python test_alarm_init.py
```

### Test 2: Test Periodic Alarms

```bash
cat > test_periodic_alarms.py << 'EOF'
#!/usr/bin/env python3
"""Test periodic alarms"""
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from edge.rules.alarm_scheduler import AlarmScheduler

alarm_count = {'count': 0}

def alarm_callback(track_id, rule_id, camera_id, violation_details, alarm_type):
    """Callback to count alarms"""
    alarm_count['count'] += 1
    print(f"  [{alarm_count['count']}] Alarm received: type={alarm_type}, track_id={track_id}, rule_id={rule_id}")

# Create scheduler with short interval for testing
scheduler = AlarmScheduler(
    periodic_interval_seconds=2.0,  # 2 seconds for testing
    alarm_callback=alarm_callback
)

# Register a violation
violation_details = {
    'rule_name': 'test_rule',
    'severity': 'high',
    'details': {}
}

print("Registering violation...")
scheduler.register_violation(
    track_id=1,
    rule_id='test_rule_1',
    camera_id='cam_1',
    violation_details=violation_details
)

# Start scheduler
print("Starting alarm scheduler...")
scheduler.start()

# Wait for periodic alarms
print("Waiting for periodic alarms (10 seconds)...")
time.sleep(10)

# Stop scheduler
print("Stopping alarm scheduler...")
scheduler.stop()

print(f"\n✅ Test completed: {alarm_count['count']} alarms received")
print("   Expected: At least 5 alarms (1 immediate + ~4 periodic)")
EOF

python test_periodic_alarms.py
```

**Expected Output:**
```
Registering violation...
Starting alarm scheduler...
Waiting for periodic alarms (10 seconds)...
  [1] Alarm received: type=periodic, track_id=1, rule_id=test_rule_1
  [2] Alarm received: type=periodic, track_id=1, rule_id=test_rule_1
  [3] Alarm received: type=periodic, track_id=1, rule_id=test_rule_1
  [4] Alarm received: type=periodic, track_id=1, rule_id=test_rule_1
  [5] Alarm received: type=periodic, track_id=1, rule_id=test_rule_1
Stopping alarm scheduler...

✅ Test completed: 5 alarms received
   Expected: At least 5 alarms (1 immediate + ~4 periodic)
```

### Test 3: Test Pre/Post-Event Alarms

```bash
cat > test_event_alarms.py << 'EOF'
#!/usr/bin/env python3
"""Test pre/post-event alarms"""
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from edge.rules.alarm_scheduler import AlarmScheduler

alarms_received = []

def alarm_callback(track_id, rule_id, camera_id, violation_details, alarm_type):
    """Callback to track alarms"""
    timestamp = time.time()
    alarms_received.append({
        'type': alarm_type,
        'timestamp': timestamp,
        'track_id': track_id
    })
    print(f"  [{len(alarms_received)}] {alarm_type.upper()} alarm at {timestamp:.3f}")

# Create scheduler
scheduler = AlarmScheduler(
    pre_event_seconds=0.5,
    post_event_seconds=0.5,
    alarm_callback=alarm_callback
)

# Start scheduler
print("Starting alarm scheduler...")
scheduler.start()

# Schedule pre-event alarm (event in 1 second)
event_time = time.time() + 1.0
print(f"Scheduling pre-event alarm (event at {event_time:.3f})...")
scheduler.schedule_pre_event_alarm(
    event_timestamp=event_time,
    track_id=1,
    rule_id='test_rule',
    camera_id='cam_1',
    violation_details={'rule_name': 'test', 'severity': 'high'}
)

# Schedule post-event alarm (event now)
current_time = time.time()
print(f"Scheduling post-event alarm (event at {current_time:.3f})...")
scheduler.schedule_post_event_alarm(
    event_timestamp=current_time,
    track_id=1,
    rule_id='test_rule',
    camera_id='cam_1',
    violation_details={'rule_name': 'test', 'severity': 'high'}
)

# Wait for alarms
print("Waiting for alarms (2 seconds)...")
time.sleep(2)

# Stop scheduler
print("Stopping alarm scheduler...")
scheduler.stop()

print(f"\n✅ Test completed: {len(alarms_received)} alarms received")
for alarm in alarms_received:
    print(f"   - {alarm['type']} alarm")
EOF

python test_event_alarms.py
```

**Expected Output:**
```
Starting alarm scheduler...
Scheduling pre-event alarm (event at 1234567890.500)...
Scheduling post-event alarm (event at 1234567890.000)...
Waiting for alarms (2 seconds)...
  [1] POST_EVENT alarm at 1234567890.500
  [2] PRE_EVENT alarm at 1234567890.000

✅ Test completed: 2 alarms received
   - post_event alarm
   - pre_event alarm
```

---

## Integration Testing with Full System

### Test 4: Test with Edge Application

1. **Create a test configuration** with alarm settings enabled:

```bash
# Copy example config
cp configs/edge/example_edge_config.yaml configs/edge/test_alarm_config.yaml

# Edit to enable alarms and set short intervals for testing
# Make sure alarms section has:
#   periodic_interval_seconds: 4.0
#   pre_event_seconds: 0.5
#   post_event_seconds: 0.5
#   enabled: true
```

2. **Run the edge application** with test video:

```bash
python -m edge.app.main \
    --config configs/edge/test_alarm_config.yaml \
    --video data/input_videos/1.mp4 \
    --duration 60
```

3. **Monitor logs** for alarm messages:

```bash
# Watch logs for alarm messages
tail -f logs/edge_node.log | grep -i alarm

# Or check for alarm events in upload queue
# (if you have backend running)
```

**Expected Log Messages:**
```
INFO - Alarm scheduler initialized: periodic=4.0s, pre_event=0.5s, post_event=0.5s
INFO - Alarm scheduler threads started
INFO - Alarm sent: type=periodic, track_id=1, rule_id=ppe_hardhat_required, camera_id=cam_001
INFO - Alarm sent: type=pre_event, track_id=1, rule_id=ppe_hardhat_required, camera_id=cam_001
INFO - Alarm sent: type=post_event, track_id=1, rule_id=ppe_hardhat_required, camera_id=cam_001
```

### Test 5: Verify Alarms in Upload Queue

If you have a backend running, you can check if alarms are being queued:

```bash
# Check upload queue database
sqlite3 /tmp/event_queue.db "SELECT event_id, rule_id, timestamp, payload FROM events WHERE payload LIKE '%alarm_type%' ORDER BY timestamp DESC LIMIT 10;"
```

Or check the JSON export if enabled:

```bash
# If events_json_path is set in config
cat events.json | jq '.[] | select(.details.alarm_type != null) | {timestamp, alarm_type: .details.alarm_type, track_id: .track_ids[0]}'
```

---

## Verification Checklist

### ✅ Unit Tests
- [ ] All unit tests pass
- [ ] Alarm scheduler initializes correctly
- [ ] Violations can be registered and cleared
- [ ] Pre/post-event alarms can be scheduled
- [ ] Periodic alarms fire at correct intervals

### ✅ Integration Tests
- [ ] Alarm scheduler starts with edge application
- [ ] Alarms are sent when violations occur
- [ ] Periodic alarms continue while violation is active
- [ ] Pre-event alarms fire before events
- [ ] Post-event alarms fire after events
- [ ] Alarms are queued for upload

### ✅ Configuration
- [ ] Alarm settings are loaded from config
- [ ] Alarm scheduler can be disabled via config
- [ ] Intervals are configurable (periodic, pre-event, post-event)

---

## Troubleshooting

### Issue: Alarms not being sent

**Check:**
1. Alarm scheduler is enabled in config:
   ```yaml
   alarms:
     enabled: true
   ```

2. Alarm scheduler is initialized:
   ```bash
   grep "Alarm scheduler initialized" logs/edge_node.log
   ```

3. Violations are being registered:
   ```bash
   grep "Registered new violation" logs/edge_node.log
   ```

### Issue: Periodic alarms not firing

**Check:**
1. Violation is still active (track hasn't been cleaned up)
2. Periodic interval is not too long
3. Alarm scheduler threads are running:
   ```bash
   grep "Alarm scheduler threads started" logs/edge_node.log
   ```

### Issue: Pre/post-event alarms not firing

**Check:**
1. Event timestamp is correct
2. Alarm time hasn't already passed
3. Scheduled alarm thread is running

---

## Performance Testing

### Test Alarm Scheduler Performance

```bash
cat > test_alarm_performance.py << 'EOF'
#!/usr/bin/env python3
"""Test alarm scheduler performance"""
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from edge.rules.alarm_scheduler import AlarmScheduler

alarm_count = {'count': 0}

def alarm_callback(*args, **kwargs):
    alarm_count['count'] += 1

# Create scheduler
scheduler = AlarmScheduler(
    periodic_interval_seconds=0.1,  # Very short for stress test
    alarm_callback=alarm_callback
)

scheduler.start()

# Register many violations
print("Registering 100 violations...")
for i in range(100):
    scheduler.register_violation(
        track_id=i,
        rule_id=f'rule_{i % 10}',
        camera_id='cam_1',
        violation_details={'rule_name': f'rule_{i}', 'severity': 'high'}
    )

# Wait and measure
start_time = time.time()
time.sleep(2.0)
end_time = time.time()

scheduler.stop()

print(f"✅ Performance test completed")
print(f"   Violations registered: 100")
print(f"   Alarms received: {alarm_count['count']}")
print(f"   Time elapsed: {end_time - start_time:.2f}s")
print(f"   Alarms per second: {alarm_count['count'] / (end_time - start_time):.2f}")
EOF

python test_alarm_performance.py
```

---

## Next Steps

After testing:

1. **Adjust intervals** in config if needed:
   ```yaml
   alarms:
     periodic_interval_seconds: 4.0  # Adjust based on requirements
     pre_event_seconds: 0.5
     post_event_seconds: 0.5
   ```

2. **Monitor in production**:
   - Check logs regularly
   - Monitor alarm queue size
   - Verify alarms are being uploaded

3. **Optimize if needed**:
   - Adjust check intervals for better performance
   - Tune cleanup frequency
   - Monitor thread CPU usage

