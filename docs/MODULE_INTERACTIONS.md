# Module Interactions and Data Flow Diagrams

## Overview

This document describes how modules interact with each other, including data dependencies, call sequences, and integration points.

---

## System-Wide Module Interaction

```
┌─────────────────────────────────────────────────────────────────┐
│                    SafetyComplianceEdge                         │
│                      (Orchestrator)                             │
└─────────────────────────────────────────────────────────────────┘
                              │
        ┌─────────────────────┼─────────────────────┐
        │                     │                     │
        ▼                     ▼                     ▼
┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│ CameraManager│    │ FrameBuffer  │    │ RuleEngine   │
│              │    │              │    │              │
│ - Streams    │───▶│ - Circular   │───▶│ - Evaluates  │
│ - FPS control│    │ - Multi-cam  │    │ - Temporal   │
│ - Hot add    │    │ - Clip gen   │    │ - Cooldown   │
└──────────────┘    └──────────────┘    └──────────────┘
        │                     │                     │
        │                     │                     │
        ▼                     ▼                     ▼
┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│ObjectDetector│    │EventBuffer   │    │StoreAndForw. │
│              │    │              │    │Queue         │
│ - YOLO       │    │ - Snapshots  │    │              │
│ - NMS        │    │ - Video clips│    │ - SQLite     │
│ - Filter     │    │ - Encoding   │    │ - Retry logic│
└──────────────┘    └──────────────┘    └──────────────┘
        │
        ├──────────────────────────────────────┐
        │                                      │
        ▼                                      ▼
┌──────────────┐                      ┌──────────────┐
│   Tracker    │                      │PPEDetector   │
│              │                      │              │
│ - ByteTrack  │                      │ - 12 PPE     │
│ - Kalman     │                      │ - Zone-aware │
│ - Matching   │                      │ - Compliance │
└──────────────┘                      └──────────────┘
        │                                      │
        │                                      │
        ▼                                      ▼
┌──────────────┐                      ┌──────────────┐
│VehicleDetect │                      │SmokeFireDet. │
│              │                      │              │
│ - Classify   │                      │ - Temporal   │
│ - Proximity  │                      │ - Severity   │
└──────────────┘                      └──────────────┘
```

---

## Frame Processing Sequence

### Complete Frame Processing Flow

```
┌──────────────────────────────────────────────────────────────┐
│ Step 1: Frame Capture                                        │
│                                                              │
│ CameraStream.capture_loop()                                  │
│   ├─▶ cv2.VideoCapture.read()                               │
│   ├─▶ Frame (np.ndarray)                                    │
│   └─▶ Timestamp (float)                                     │
│                                                              │
│ Output: Frame + Camera ID + Timestamp                       │
└──────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌──────────────────────────────────────────────────────────────┐
│ Step 2: Frame Buffering                                      │
│                                                              │
│ MultiCameraFrameBuffer.add_frame()                          │
│   ├─▶ Create BufferedFrame                                  │
│   ├─▶ Store in CircularFrameBuffer                          │
│   └─▶ Maintain sliding window (30s)                         │
│                                                              │
│ Output: BufferedFrame (with metadata)                       │
└──────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌──────────────────────────────────────────────────────────────┐
│ Step 3: Object Detection                                     │
│                                                              │
│ ObjectDetector.detect(frame)                                 │
│   ├─▶ Preprocess frame                                       │
│   ├─▶ YOLO model inference                                   │
│   ├─▶ Apply NMS                                              │
│   └─▶ Filter by confidence                                   │
│                                                              │
│ Output: List[Detection]                                      │
│   - bbox, confidence, class_id, class_name                  │
└──────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌──────────────────────────────────────────────────────────────┐
│ Step 4: Multi-Object Tracking                                │
│                                                              │
│ MultiObjectTracker.update(detections)                        │
│   ├─▶ Predict existing tracks (Kalman)                      │
│   ├─▶ Match detections to tracks (IoU)                      │
│   ├─▶ Update matched tracks                                  │
│   └─▶ Create new tracks                                      │
│                                                              │
│ Output: Detections with track_id                            │
└──────────────────────────────────────────────────────────────┘
                            │
        ┌───────────────────┴───────────────────┐
        │                                       │
        ▼                                       ▼
┌──────────────────────┐            ┌──────────────────────┐
│ Step 5a: Filter      │            │ Step 5b: Filter      │
│ Persons              │            │ Vehicles             │
│                      │            │                      │
│ ObjectDetector.      │            │ ObjectDetector.      │
│   filter_persons()   │            │   filter_vehicles()  │
│                      │            │                      │
│ Output: Persons      │            │ Output: Vehicles     │
└──────────────────────┘            └──────────────────────┘
        │                                       │
        │                                       │
        ▼                                       ▼
┌──────────────────────────────────────────────────────────────┐
│ Step 6: Parallel Detection Pipelines                         │
│                                                              │
│ ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│ │PPE Detection │  │Vehicle Detect│  │Smoke/Fire    │      │
│ │              │  │              │  │Detection     │      │
│ │For each      │  │Classify      │  │Temporal      │      │
│ │person:       │  │vehicles      │  │analysis      │      │
│ │ - Extract    │  │              │  │              │      │
│ │ - Detect PPE │  │Output:       │  │Output:       │      │
│ │ - Check zones│  │Vehicle list  │  │Alert list    │      │
│ │              │  │              │  │              │      │
│ │Output:       │  │              │  │              │      │
│ │Dict[track_id,│  │              │  │              │      │
│ │  PPE items]  │  │              │  │              │      │
│ └──────────────┘  └──────────────┘  └──────────────┘      │
└──────────────────────────────────────────────────────────────┘
                            │
                    ┌───────┴───────┐
                    │               │
                    ▼               ▼
┌──────────────────────────────────────────────────────────────┐
│ Step 7: Rule Evaluation                                      │
│                                                              │
│ RuleEngine.evaluate()                                        │
│   ├─▶ For each rule:                                        │
│   │   ├─▶ Check schedule                                    │
│   │   ├─▶ Evaluate conditions                               │
│   │   ├─▶ Apply temporal smoothing                          │
│   │   ├─▶ Check cooldown                                    │
│   │   └─▶ Generate violations                               │
│   └─▶ Return violation list                                 │
│                                                              │
│ Input: Detections, PPE, Vehicles, Smoke/Fire                │
│ Output: List[RuleViolation]                                 │
└──────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌──────────────────────────────────────────────────────────────┐
│ Step 8: Event Generation                                     │
│                                                              │
│ EventBuffer.create_event()                                   │
│   ├─▶ Create Event object                                   │
│   ├─▶ Capture snapshot                                      │
│   ├─▶ Generate video clip (from frame buffer)               │
│   ├─▶ Encode video                                          │
│   └─▶ Store event metadata                                  │
│                                                              │
│ Output: Event object                                         │
└──────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌──────────────────────────────────────────────────────────────┐
│ Step 9: Queue and Upload                                     │
│                                                              │
│ StoreAndForwardQueue.enqueue()                               │
│   ├─▶ Serialize to JSON                                     │
│   ├─▶ Store in SQLite                                       │
│   └─▶ Trigger upload worker                                 │
│                                                              │
│ Upload Worker (background):                                  │
│   ├─▶ HTTP POST to backend                                  │
│   ├─▶ Handle retries                                        │
│   └─▶ Update queue status                                   │
│                                                              │
│ Output: Queued event (uploaded or pending)                  │
└──────────────────────────────────────────────────────────────┘
```

---

## Module Dependencies

### Dependency Graph

```
SafetyComplianceEdge
    ├─▶ CameraManager (no dependencies)
    │   └─▶ CameraStream (OpenCV)
    │
    ├─▶ MultiCameraFrameBuffer (no dependencies)
    │
    ├─▶ ObjectDetector (YOLO/Ultralytics)
    │
    ├─▶ MultiObjectTracker (filterpy, lap)
    │   └─▶ Depends on: ObjectDetector output
    │
    ├─▶ PPEDetector (YOLO/PPE model)
    │   ├─▶ Depends on: ObjectDetector (persons)
    │   └─▶ Depends on: ZoneManager (requirements)
    │
    ├─▶ VehicleDetector
    │   └─▶ Depends on: ObjectDetector output
    │
    ├─▶ SmokeFireDetector (YOLO/temporal model)
    │
    ├─▶ ZoneManager (no dependencies)
    │
    ├─▶ ScheduleManager (no dependencies)
    │
    ├─▶ ProximityDetector
    │   └─▶ Depends on: DistanceEstimator
    │
    ├─▶ RuleEngine
    │   ├─▶ Depends on: ZoneManager
    │   ├─▶ Depends on: ScheduleManager
    │   ├─▶ Depends on: ProximityDetector
    │   ├─▶ Depends on: CooldownManager
    │   └─▶ Consumes: All detector outputs
    │
    ├─▶ AlarmScheduler
    │   ├─▶ Depends on: RuleEngine (violations)
    │   ├─▶ Depends on: EventBuffer (event timestamps)
    │   └─▶ Produces: Alarm events (periodic, pre-event, post-event)
    │
    ├─▶ EventBuffer
    │   └─▶ Depends on: MultiCameraFrameBuffer
    │
    └─▶ StoreAndForwardQueue (SQLite)
        ├─▶ Depends on: EventBuffer output
        └─▶ Depends on: AlarmScheduler output (alarm events)
```

---

## Data Flow Between Modules

### 1. Camera → Frame Buffer

**Interface:**
```python
# CameraManager callback
frame_callback(camera_id: str, frame: np.ndarray, timestamp: float)

# FrameBuffer
MultiCameraFrameBuffer.add_frame(camera_id, frame, timestamp)
```

**Data Transformation:**
- Raw frame → BufferedFrame with metadata
- Timestamp preserved
- Frame stored in circular buffer

---

### 2. Frame Buffer → Object Detector

**Interface:**
```python
# Frame available in callback
ObjectDetector.detect(frame: np.ndarray) -> List[Dict]
```

**Data Transformation:**
- np.ndarray (BGR) → List of detection dictionaries
- Each detection: bbox, confidence, class_id, class_name

---

### 3. Object Detector → Tracker

**Interface:**
```python
# Convert detections to array format
det_array = np.array([[x1, y1, x2, y2, conf, class_id], ...])

# Tracker
MultiObjectTracker.update(det_array) -> np.ndarray
```

**Data Transformation:**
- List[Detection] → np.ndarray[N, 6]
- Added track_id: np.ndarray[M, 6] (last column is track_id)

---

### 4. Tracker → PPE Detector

**Interface:**
```python
# Filter persons with track IDs
persons = ObjectDetector.filter_persons(detections)

# For each person
PPEDetector.check_compliance(
    frame, person_bbox, zone_ids, track_id
) -> Dict
```

**Data Transformation:**
- Person detection + track_id → PPE compliance dictionary
- Adds: detected_ppe, required_ppe, missing_ppe, compliant

---

### 5. Detector Outputs → Rule Engine

**Interface:**
```python
RuleEngine.evaluate(
    detections: List[Dict],          # All detections with track_id
    frame_size: tuple,
    detected_ppe: Dict[int, Set],    # track_id → PPE items
    detected_actions: Optional[Dict],
    smoke_fire_alerts: List[Dict]
) -> List[RuleViolation]
```

**Data Aggregation:**
- Combines outputs from multiple detectors
- Applies zone and schedule filters
- Generates violations based on rules

---

### 6. Rule Engine → Alarm Scheduler

**Interface:**
```python
# Register violation for periodic alarms
AlarmScheduler.register_violation(
    track_id, rule_id, camera_id, violation_details
)

# Schedule pre/post-event alarms (called from _create_event)
AlarmScheduler.schedule_pre_event_alarm(
    event_timestamp, track_id, rule_id, camera_id, violation_details
)
AlarmScheduler.schedule_post_event_alarm(
    event_timestamp, track_id, rule_id, camera_id, violation_details
)
```

**Data Transformation:**
- RuleViolation → ActiveViolation (for periodic alarms)
- Event timestamp → ScheduledAlarm (for pre/post-event alarms)
- AlarmScheduler sends alarms via callback → UploadQueue

**Alarm Flow:**
- Periodic: Background thread checks violations every 0.1s, sends alarm every 4s (configurable)
- Pre-event: Scheduled alarm fires at `event_timestamp - pre_event_seconds`
- Post-event: Scheduled alarm fires at `event_timestamp + post_event_seconds`

---

### 7. Alarm Scheduler → Upload Queue

**Interface:**
```python
# Alarm callback (from AlarmScheduler)
_send_alarm(track_id, rule_id, camera_id, violation_details, alarm_type)
    ↓
UploadQueue.enqueue(
    event_id=f"alarm_{track_id}_{rule_id}_{timestamp}",
    camera_id, rule_id, timestamp, severity, payload
)
```

**Data Transformation:**
- Alarm event → JSON payload with `alarm_type` field
- Queued same as regular events
- Payload includes: `alarm_type`, `is_periodic_alarm`, `is_pre_event_alarm`, `is_post_event_alarm`

---

### 8. Rule Engine → Event Buffer

**Interface:**
```python
# For each violation
EventBuffer.create_event(
    camera_id, rule_id, severity, track_ids,
    bboxes, zone_id, details
) -> Event
```

**Data Transformation:**
- RuleViolation → Event object
- Adds: event_id, snapshot_path, video_clip_path, status

---

### 9. Event Buffer → Store and Forward Queue

**Interface:**
```python
StoreAndForwardQueue.enqueue(
    event_id, camera_id, rule_id, timestamp,
    severity, payload
)
```

**Data Transformation:**
- Event object → JSON serialized payload
- Stored in SQLite database
- Queued for upload

---

## Module Communication Patterns

### 1. Callback Pattern

**Used by:** CameraManager → SafetyComplianceEdge

```python
# CameraManager calls callback for each frame
frame_callback(camera_id, frame, timestamp)

# SafetyComplianceEdge implements callback
def _on_frame(self, camera_id, frame, timestamp):
    # Process frame
```

---

### 2. Sequential Pipeline Pattern

**Used by:** Detection pipeline

```python
# Each stage processes output of previous stage
detections = object_detector.detect(frame)
tracked = tracker.update(detections)
persons = filter_persons(tracked)
ppe_results = ppe_detector.check(persons)
```

---

### 3. Parallel Processing Pattern

**Used by:** Multiple detection modules

```python
# Run in parallel (conceptually)
ppe_results = ppe_detector.check(persons)
vehicles = vehicle_detector.detect(detections)
smoke_fire = smoke_fire_detector.detect(frame)

# Combine results
violations = rule_engine.evaluate(
    detections, ppe_results, vehicles, smoke_fire
)
```

---

### 4. Observer Pattern (Future)

**Potential for:** Event notifications

```python
# Could implement:
event_observers = []
for observer in event_observers:
    observer.on_event(event)
```

---

### 5. Producer-Consumer Pattern

**Used by:** StoreAndForwardQueue

```python
# Producer: EventBuffer
queue.enqueue(event)

# Consumer: Upload worker (background thread)
while running:
    event = queue.dequeue()
    upload(event)
```

---

## Configuration Flow

```
Config File (YAML)
    │
    ▼
SafetyComplianceEdge._load_config()
    │
    ├─▶ CameraManager (camera configs)
    ├─▶ ObjectDetector (model path, device, thresholds)
    ├─▶ PPEDetector (model path, default PPE)
    ├─▶ VehicleDetector (enabled classes)
    ├─▶ SmokeFireDetector (model path, temporal window)
    ├─▶ ZoneManager (zone definitions)
    ├─▶ ScheduleManager (schedule definitions)
    ├─▶ RuleEngine (rule definitions)
    └─▶ EventBuffer (clip settings)
```

---

## Error Propagation

### Error Handling Strategy

```
Module Error
    │
    ├─▶ Log error
    ├─▶ Return empty/default result
    │   └─▶ Continue pipeline with degraded data
    │
    └─▶ Critical error
        └─▶ Stop module (if non-critical)
        └─▶ Stop system (if critical)
```

**Examples:**

1. **Object Detector fails:**
   - Log error
   - Return empty detection list
   - Pipeline continues (no detections processed)

2. **Tracker fails:**
   - Log error
   - Continue without track IDs
   - Detections processed without tracking

3. **Rule Engine fails:**
   - Log error
   - Skip failed rule
   - Continue with other rules

4. **Backend upload fails:**
   - Log error
   - Queue event for retry
   - Continue processing new events

---

## Threading Model

### Thread-Safe Modules

All modules use thread-safe data structures:

1. **CameraManager**: Thread-safe camera dictionary (lock)
2. **FrameBuffer**: Thread-safe circular buffer (lock)
3. **RuleEngine**: Thread-safe statistics (lock)
4. **StoreAndForwardQueue**: Thread-safe SQLite operations

### Threading Architecture

```
Main Thread
    │
    ├─▶ CameraManager.start_all()
    │   └─▶ Spawns: Camera capture threads (one per camera)
    │
    ├─▶ EventBuffer.start()
    │   └─▶ Spawns: Video encoding thread (if needed)
    │
    └─▶ StoreAndForwardQueue.start_upload_worker()
        └─▶ Spawns: Upload worker thread

Camera Thread (per camera)
    │
    └─▶ Continuously captures frames
        └─▶ Calls frame_callback (main thread)
```

---

## Performance Considerations

### Bottleneck Analysis

1. **Object Detection**: Typically slowest (GPU inference)
   - Solution: Batch processing, model optimization

2. **PPE Detection**: Slower per person
   - Solution: Parallel processing, model optimization

3. **Video Encoding**: CPU intensive
   - Solution: Hardware acceleration, async encoding

4. **Backend Upload**: Network dependent
   - Solution: Store-and-forward, compression

### Optimization Strategies

1. **Parallel Detection**: Run PPE, vehicle, smoke/fire detection in parallel
2. **Frame Skipping**: Process every Nth frame if needed
3. **Resolution Reduction**: Resize frames for detection if appropriate
4. **Model Selection**: Use smaller/faster models for edge deployment
5. **Caching**: Cache zone calculations, calibration data

---

## Integration Points

### External Systems

1. **Camera Systems**: RTSP streams
   - Interface: OpenCV VideoCapture
   - Protocol: RTSP over network

2. **Backend API**: Event service
   - Interface: HTTP REST API
   - Protocol: JSON over HTTP

3. **Storage**: SQLite database
   - Interface: SQL queries
   - Protocol: SQLite database file

4. **File System**: Video clips, snapshots
   - Interface: File I/O
   - Format: MP4 (H.264), JPEG/PNG

---

## Summary

The Safety Compliance System uses a combination of:

1. **Sequential Pipeline**: Frame → Detection → Tracking → Rules → Events
2. **Parallel Processing**: Multiple detection modules run independently
3. **Callback Pattern**: Camera frames trigger processing
4. **Producer-Consumer**: Event queue with background upload
5. **Thread-Safe Operations**: Locks protect shared data structures

This architecture enables real-time processing of multiple camera streams while maintaining data consistency and error resilience.

