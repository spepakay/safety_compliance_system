# Data Flow Documentation

## Overview

This document provides a detailed description of how data flows through each module and across modules in the Safety Compliance System. It covers data structures, transformations, and interactions at each stage of processing.

---

## Table of Contents

1. [System Architecture Overview](#system-architecture-overview)
2. [Frame Capture and Initial Processing](#frame-capture-and-initial-processing)
3. [Detection Pipeline](#detection-pipeline)
4. [Tracking Pipeline](#tracking-pipeline)
5. [PPE Detection Pipeline](#ppe-detection-pipeline)
6. [Vehicle Detection Pipeline](#vehicle-detection-pipeline)
7. [Smoke/Fire Detection Pipeline](#smokefire-detection-pipeline)
8. [Rule Evaluation Pipeline](#rule-evaluation-pipeline)
9. [Alarm Scheduling Pipeline](#alarm-scheduling-pipeline)
10. [Event Generation and Storage](#event-generation-and-storage)
11. [Data Structures Reference](#data-structures-reference)
12. [Cross-Module Data Flow](#cross-module-data-flow)

---

## System Architecture Overview

The Safety Compliance System processes video frames through a multi-stage pipeline:

```
Camera Stream → Frame Buffer → Object Detection → Tracking → 
PPE/Vehicle Detection → Rule Evaluation → Event Generation → Storage/Upload
```

Each stage transforms and enriches the data, adding metadata and detection results as the frame progresses through the system.

---

## Frame Capture and Initial Processing

### Module: `CameraManager` / `CameraStream`

**Input:**
- RTSP stream URL
- Camera configuration (resolution, FPS, etc.)

**Processing:**
1. Connect to RTSP stream using OpenCV VideoCapture
2. Capture frames from stream at configured FPS
3. Apply rate limiting to match target FPS
4. Optionally resize frames if resolution specified

**Output:**
- Raw frame data: `np.ndarray` (BGR format, shape: [height, width, 3])
- Timestamp: `float` (Unix timestamp)
- Camera ID: `str`

**Data Flow:**
```python
# Frame callback
_on_frame(camera_id: str, frame: np.ndarray, timestamp: float)
    ↓
Frame added to FrameBuffer
    ↓
Processed through detection pipeline
```

**Key Data Structures:**
- `CameraConfig`: Configuration for camera (ID, URL, FPS, zones, etc.)
- `CameraStatus`: Status information (state, FPS, error count, etc.)

---

## Detection Pipeline

### Module: `FrameBuffer`

**Input:**
- Frame: `np.ndarray`
- Camera ID: `str`
- Timestamp: `float`

**Processing:**
1. Store frame in circular buffer with metadata
2. Maintain sliding window of recent frames (default: 30 seconds)
3. Enable retrieval of frames by timestamp range

**Output:**
- Buffered frame with metadata: `BufferedFrame`
  - Frame: `np.ndarray`
  - Timestamp: `float`
  - Frame ID: `int`
  - Camera ID: `str`
  - Metadata: `Dict[str, Any]`

**Data Structure:**
```python
@dataclass
class BufferedFrame:
    frame: np.ndarray              # BGR image data
    timestamp: float                # Unix timestamp
    frame_id: int                   # Sequential frame identifier
    camera_id: str                  # Source camera
    metadata: Dict[str, Any]        # Additional metadata
```

---

### Module: `ObjectDetector`

**Input:**
- Frame: `np.ndarray` (BGR format, [H, W, 3])
- Optional: Detection configuration (confidence threshold, device)

**Processing:**
1. Preprocess frame for model input (resize if needed, normalize)
2. Run YOLO/YOLOv8 model inference
3. Apply Non-Maximum Suppression (NMS) to remove duplicate detections
4. Filter detections by confidence threshold
5. Extract bounding boxes, confidence scores, and class IDs

**Output:**
- List of detections: `List[Dict]`

**Detection Dictionary Structure:**
```python
{
    'bbox': [x1, y1, x2, y2],      # Bounding box coordinates (normalized or pixel)
    'confidence': float,            # Detection confidence (0.0-1.0)
    'class_id': int,                # Class ID from model
    'class_name': str,              # Class name (e.g., 'person', 'forklift')
}
```

**Data Transformation:**
```
Raw Frame (BGR) 
    ↓
Model Input (Preprocessed)
    ↓
Model Output (Raw detections)
    ↓
NMS + Filtering
    ↓
Detection List (Structured)
```

**Classes Detected:**
- Persons: `['person']`
- Vehicles: `['forklift', 'truck', 'loader', 'crane', 'pallet_jack', 'car', 'bus', 'motorcycle']`
- Industrial objects: `['hardhat', 'vest', 'gloves', 'safety_glasses', 'mask', 'boots', ...]`

---

## Tracking Pipeline

### Module: `MultiObjectTracker` (ByteTrack)

**Input:**
- Detections: `List[Dict]` or `np.ndarray` (shape: [N, 6])
  - Format: `[x1, y1, x2, y2, confidence, class_id]`

**Processing:**
1. Predict current positions of existing tracks using Kalman filter
2. Associate detections with existing tracks using IoU matching
3. Update matched tracks with new detections
4. Create new tracks for unmatched detections
5. Remove tracks that haven't been matched for N frames (max_age)

**Output:**
- Tracked detections: `np.ndarray` (shape: [M, 6])
  - Format: `[x1, y1, x2, y2, confidence, track_id]`

**Data Structure:**
Each tracked object has:
- Track ID: `int` (persistent across frames)
- Bounding box: `[x1, y1, x2, y2]`
- Confidence: `float`
- Kalman filter state (position, velocity)
- Track age and hit count

**Data Flow:**
```
Frame N Detections → Track Association → Track Updates
    ↓
Frame N+1 Detections → Track Association → Track Updates
    ↓
Persistent Track IDs across frames
```

**Track Lifecycle:**
1. **New Track**: Created for unmatched detection (hit_count = 1)
2. **Active Track**: Matched with detection (hit_count incremented)
3. **Lost Track**: Not matched but still tracked (age incremented)
4. **Removed Track**: Age exceeds max_age threshold

---

## PPE Detection Pipeline

### Module: `PPEDetector`

**Input:**
- Frame: `np.ndarray` (BGR format)
- Person bounding box: `[x1, y1, x2, y2]`
- Track ID: `int`
- Zone IDs: `List[str]` (for zone-aware requirements)

**Processing:**
1. Extract person region from frame using bounding box
2. Run PPE detection model on person region
3. Classify detected PPE items (12 types: hardhat, vest, boots, etc.)
4. Get required PPE for zones where person is located
5. Compare detected PPE with required PPE
6. Calculate compliance status

**Output:**
- Compliance dictionary: `Dict[str, Any]`

**Compliance Dictionary Structure:**
```python
{
    'compliant': bool,                      # Overall compliance status
    'detected_ppe': List[str],              # PPE items detected
    'required_ppe': List[str],              # PPE items required
    'missing_ppe': List[str],               # PPE items missing
    'confidence': float,                    # Detection confidence
    'zone_ids': List[str],                  # Zones where person is located
    'track_id': int                         # Person track ID
}
```

**PPE Types:**
- Head: `hardhat`, `safety_glasses`, `goggles`, `face_shield`, `mask`, `respirator`, `ear_protection`
- Body: `vest`, `coveralls`, `harness`
- Hands: `gloves`
- Feet: `boots`

**Data Flow:**
```
Frame + Person BBox → Person Region Extraction
    ↓
PPE Model Inference
    ↓
PPE Classification (12 types)
    ↓
Zone-based Requirement Check
    ↓
Compliance Calculation
    ↓
Compliance Dictionary
```

---

## Vehicle Detection Pipeline

### Module: `VehicleDetector`

**Input:**
- Object detections: `List[Dict]` (from ObjectDetector)

**Processing:**
1. Filter detections by vehicle classes
2. Classify vehicle types (forklift, truck, loader, crane, pallet_jack)
3. Extract vehicle bounding boxes and metadata
4. Optionally refine detections with vehicle-specific model

**Output:**
- Vehicle detections: `List[Dict]`

**Vehicle Detection Dictionary Structure:**
```python
{
    'bbox': [x1, y1, x2, y2],       # Vehicle bounding box
    'confidence': float,             # Detection confidence
    'vehicle_type': str,             # 'forklift', 'truck', etc.
    'track_id': int,                 # Track ID (if tracked)
    'class_id': int                  # Original class ID
}
```

**Vehicle Types:**
- `forklift` (proximity threshold: 3m)
- `truck` (proximity threshold: 5m)
- `loader` (proximity threshold: 4m)
- `crane` (proximity threshold: 8m)
- `pallet_jack` (proximity threshold: 2m)

**Data Flow:**
```
All Detections → Filter Vehicle Classes
    ↓
Vehicle Classification
    ↓
Vehicle Detections List
```

---

## Smoke/Fire Detection Pipeline

### Module: `SmokeFireDetector`

**Input:**
- Frame: `np.ndarray` (BGR format)
- Optional: Previous frames (for temporal analysis)
- Optional: Semantic map

**Processing:**
1. Run smoke/fire detection model on frame
2. Apply temporal smoothing (multi-frame analysis) to reduce false positives
3. Calculate severity based on area coverage and temporal consistency
4. Classify hazard type (fire, smoke, spark, etc.)

**Output:**
- List of smoke/fire alerts: `List[Dict]`

**Smoke/Fire Alert Dictionary Structure:**
```python
{
    'bbox': [x1, y1, x2, y2],           # Hazard bounding box
    'confidence': float,                 # Detection confidence
    'hazard_type': str,                  # 'fire', 'smoke', 'spark'
    'severity': str,                     # 'critical', 'high', 'medium', 'low'
    'area_ratio': float,                 # Coverage ratio (0.0-1.0)
    'temporal_consistency': float,       # Consistency across frames (0.0-1.0)
    'timestamp': float                   # Detection timestamp
}
```

**Temporal Analysis:**
- Maintains frame buffer (default: 10 frames)
- Calculates consistency score across frames
- Filters transient detections (e.g., reflections, steam)

**Data Flow:**
```
Frame → Smoke/Fire Model Inference
    ↓
Temporal Consistency Check (10-frame window)
    ↓
Severity Calculation
    ↓
Alert List
```

---

## Rule Evaluation Pipeline

### Module: `RuleEngine`

**Input:**
- Detections: `List[Dict]` (with track IDs)
- Detected PPE: `Dict[int, Set[str]]` (track_id → PPE items)
- Smoke/fire alerts: `List[Dict]`
- Frame size: `(width, height)`

**Processing:**
1. Separate detections into persons and vehicles
2. For each rule:
   - Check if rule is enabled and schedule is active
   - Evaluate each condition in the rule
   - Apply temporal smoothing (multi-frame consistency)
   - Check cooldown (prevent duplicate alerts)
   - Generate violations if conditions met

**Output:**
- List of rule violations: `List[RuleViolation]`

**RuleViolation Data Structure:**
```python
@dataclass
class RuleViolation:
    rule_id: str                       # Rule identifier
    rule_name: str                     # Human-readable rule name
    severity: RuleSeverity             # 'critical', 'high', 'medium', 'low', 'info'
    track_ids: List[int]               # Related track IDs
    bboxes: List[List[float]]          # Bounding boxes involved
    zone_id: Optional[str]             # Zone where violation occurred
    confidence: float                  # Violation confidence
    details: Dict                      # Rule-specific details
    timestamp: float                   # Violation timestamp
    frame_id: Optional[int]            # Frame identifier
```

**Rule Condition Types:**
1. **PPE_MISSING**: Person missing required PPE items
2. **PROXIMITY**: Vehicle too close to person
3. **ZONE_ENTRY**: Unauthorized entry into restricted zone
4. **VEHICLE_IN_ZONE**: Vehicle in restricted zone
5. **ACTION_DETECTED**: Unsafe action detected
6. **SMOKE_FIRE**: Smoke/fire hazard detected

**Data Flow:**
```
Detections + PPE + Alerts → Rule Evaluation
    ↓
Condition Checks (per rule)
    ↓
Temporal Smoothing
    ↓
Cooldown Check
    ↓
Violation List
```

**Temporal Smoothing:**
- Maintains history per (track_id, rule_id) pair
- Requires condition to be true in N frames (default: 5)
- Reduces false positives from transient detections

**Cooldown Management:**
- Prevents duplicate alerts for same (track_id, rule_id)
- Configurable cooldown period per rule (default: 300 seconds)
- Tracks last alert time per (track_id, rule_id)

---

## Alarm Scheduling Pipeline

### Module: `AlarmScheduler`

**Purpose:** Manages periodic alarms for active violations and pre/post-event alarms.

**Input:**
- Rule violations: `List[RuleViolation]`
- Event timestamps: `float`
- Track IDs: `List[int]`
- Violation details: `Dict`

**Processing:**

#### 1. Periodic Alarms

**Flow:**
```
Violation Detected
    ↓
AlarmScheduler.register_violation(track_id, rule_id, camera_id, violation_details)
    ↓
Added to _active_violations dictionary
    ↓
Immediate alarm sent (alarm_callback)
    ↓
Periodic Alarm Loop (background thread)
    ├─ Check time_since_last_alarm >= periodic_interval_seconds
    └─ Send periodic alarm every 4 seconds (configurable)
        ↓
    _send_alarm(..., alarm_type='periodic')
        ↓
    Create alarm event payload
        ↓
    UploadQueue.enqueue(...)
```

**Data Structures:**
```python
@dataclass
class ActiveViolation:
    track_id: int
    rule_id: str
    camera_id: str
    start_time: float
    last_alarm_time: float
    violation_details: dict
```

**Configuration:**
- `alarms.periodic_interval_seconds: 4.0` - Interval between periodic alarms
- `alarms.enabled: true` - Enable/disable alarm scheduler

#### 2. Pre-Event Alarms

**Flow:**
```
Event Created (event_timestamp)
    ↓
AlarmScheduler.schedule_pre_event_alarm(
    event_timestamp,
    track_id, rule_id, camera_id, violation_details
)
    ↓
Calculate: alarm_time = event_timestamp - pre_event_seconds
    ↓
Add to _scheduled_alarms dictionary
    ↓
Scheduled Alarm Loop (background thread, checks every 50ms)
    ├─ Check if current_time >= alarm_time
    └─ Send pre-event alarm
        ↓
    _send_alarm(..., alarm_type='pre_event')
        ↓
    UploadQueue.enqueue(...)
```

**Configuration:**
- `alarms.pre_event_seconds: 0.5` - Seconds before event to send alarm

#### 3. Post-Event Alarms

**Flow:**
```
Event Created (event_timestamp)
    ↓
AlarmScheduler.schedule_post_event_alarm(
    event_timestamp,
    track_id, rule_id, camera_id, violation_details
)
    ↓
Calculate: alarm_time = event_timestamp + post_event_seconds
    ↓
Add to _scheduled_alarms dictionary
    ↓
Scheduled Alarm Loop (background thread, checks every 50ms)
    ├─ Check if current_time >= alarm_time
    └─ Send post-event alarm
        ↓
    _send_alarm(..., alarm_type='post_event')
        ↓
    UploadQueue.enqueue(...)
```

**Configuration:**
- `alarms.post_event_seconds: 0.5` - Seconds after event to send alarm

**Alarm Event Payload:**
```python
{
    'camera_id': str,
    'rule_id': str,
    'rule_name': str,
    'track_ids': [int],
    'severity': str,
    'alarm_type': str,  # 'periodic', 'pre_event', 'post_event'
    'timestamp': float,
    'details': {
        'rule_name': str,
        'severity': str,
        'zone_id': str,
        'details': dict,
        'alarm_type': str,
        'is_periodic_alarm': bool,
        'is_pre_event_alarm': bool,
        'is_post_event_alarm': bool
    }
}
```

**Data Flow Summary:**
```
Rule Violation
    ├─→ Register for Periodic Alarms (every 4s)
    │   └─→ Background thread sends alarms
    │
    └─→ Event Created
        ├─→ Schedule Pre-Event Alarm (500ms before)
        │   └─→ Background thread sends at calculated time
        │
        └─→ Schedule Post-Event Alarm (500ms after)
            └─→ Background thread sends at calculated time
```

**Threading:**
- `_periodic_thread`: Background thread for periodic alarms (checks every 0.1s or 10% of interval)
- `_scheduled_thread`: Background thread for scheduled alarms (checks every 50ms)

**Cleanup:**
- `cleanup_stale_violations(active_track_ids)`: Removes violations for inactive tracks
- Called periodically (every 100 frames) in main processing loop

---

## Event Generation and Storage

### Module: `EventBuffer`

**Input:**
- Camera ID: `str`
- Rule violation: `RuleViolation`
- Frame buffer: `MultiCameraFrameBuffer`

**Processing:**
1. Create event object from violation
2. Capture snapshot frame at violation time
3. Generate video clip (pre-event + post-event frames)
4. Encode video clip (H.264/MP4)
5. Store event metadata

**Output:**
- Event object: `Event`

**Event Data Structure:**
```python
@dataclass
class Event:
    id: str                            # Unique event identifier
    camera_id: str                     # Source camera
    rule_id: str                       # Triggered rule
    severity: str                      # Event severity
    timestamp: float                   # Event timestamp
    track_ids: List[int]               # Related track IDs
    bboxes: List[List[float]]          # Bounding boxes
    zone_id: Optional[str]             # Zone identifier
    details: Dict                      # Additional details
    snapshot_path: Optional[str]       # Path to snapshot image
    video_clip_path: Optional[str]     # Path to video clip
    status: str                        # 'new', 'acknowledged', 'resolved', etc.
```

**Data Flow:**
```
Rule Violation → Event Creation
    ↓
Snapshot Capture
    ↓
Video Clip Generation (from frame buffer)
    ↓
Video Encoding
    ↓
Event Object (with file paths)
```

---

### Module: `StoreAndForwardQueue`

**Input:**
- Event: `Event` or event dictionary

**Processing:**
1. Serialize event to JSON
2. Store in SQLite queue database
3. Attempt upload to backend service
4. Retry failed uploads periodically
5. Remove successful uploads from queue

**Output:**
- Queue status and upload results

**Queue Entry Structure:**
```sql
CREATE TABLE event_queue (
    id INTEGER PRIMARY KEY,
    event_id TEXT UNIQUE,
    camera_id TEXT,
    rule_id TEXT,
    timestamp REAL,
    severity TEXT,
    payload TEXT,           -- JSON serialized event
    status TEXT,            -- 'pending', 'uploading', 'uploaded', 'failed'
    retry_count INTEGER,
    created_at REAL,
    updated_at REAL
);
```

**Data Flow:**
```
Event → Serialize to JSON
    ↓
Store in SQLite Queue
    ↓
Upload Worker (background thread)
    ↓
HTTP POST to Backend API
    ↓
Update Status (success/failure)
```

---

## Data Structures Reference

### Detection Dictionary
```python
{
    'bbox': [x1, y1, x2, y2],          # Normalized or pixel coordinates
    'confidence': float,                # 0.0-1.0
    'class_id': int,                    # Model class ID
    'class_name': str,                  # 'person', 'forklift', etc.
    'track_id': int                     # Track ID (added by tracker)
}
```

### Track Dictionary
```python
{
    'track_id': int,                    # Persistent track identifier
    'bbox': [x1, y1, x2, y2],          # Current bounding box
    'confidence': float,                # Detection confidence
    'class_name': str,                  # Object class
    'age': int,                         # Frames since last match
    'hits': int                         # Number of matches
}
```

### PPE Compliance Dictionary
```python
{
    'compliant': bool,
    'detected_ppe': List[str],          # ['hardhat', 'vest', ...]
    'required_ppe': List[str],
    'missing_ppe': List[str],
    'confidence': float,
    'zone_ids': List[str],
    'track_id': int
}
```

### Vehicle Detection Dictionary
```python
{
    'bbox': [x1, y1, x2, y2],
    'confidence': float,
    'vehicle_type': str,                # 'forklift', 'truck', etc.
    'track_id': int,
    'class_id': int
}
```

### Smoke/Fire Alert Dictionary
```python
{
    'bbox': [x1, y1, x2, y2],
    'confidence': float,
    'hazard_type': str,                 # 'fire', 'smoke', 'spark'
    'severity': str,                    # 'critical', 'high', 'medium', 'low'
    'area_ratio': float,
    'temporal_consistency': float,
    'timestamp': float
}
```

---

## Cross-Module Data Flow

### Complete Frame Processing Flow

```
1. Camera Stream (CameraManager)
   Output: Frame (np.ndarray), Camera ID, Timestamp
   ↓
2. Frame Buffer (MultiCameraFrameBuffer)
   Output: BufferedFrame (with metadata)
   ↓
3. Object Detection (ObjectDetector)
   Input: Frame
   Output: List[Detection] (bbox, confidence, class_name)
   ↓
4. Multi-Object Tracking (MultiObjectTracker)
   Input: Detections
   Output: Detections with track_id
   ↓
5. Person/Vehicle Filtering (ObjectDetector)
   Input: All detections
   Output: Persons list, Vehicles list
   ↓
6. PPE Detection (PPEDetector) - Parallel
   Input: Frame, Person bbox, Zone IDs
   Output: Dict[track_id, PPE compliance]
   ↓
7. Vehicle Detection (VehicleDetector) - Parallel
   Input: Detections (already filtered)
   Output: Vehicle detections list
   ↓
8. Smoke/Fire Detection (SmokeFireDetector) - Parallel
   Input: Frame (temporal context)
   Output: Smoke/fire alerts list
   ↓
9. Rule Evaluation (RuleEngine)
   Input: Detections, PPE results, Vehicles, Smoke/fire alerts
   Output: List[RuleViolation]
   ↓
9a. Alarm Scheduling (AlarmScheduler)
    Input: Rule violations
    ├─→ Register violations for periodic alarms
    └─→ Schedule pre/post-event alarms when events created
    Output: Alarm events (periodic, pre-event, post-event)
    ↓
10. Event Generation (EventBuffer)
    Input: Rule violations, Frame buffer
    Output: Event objects
    ↓
11. Queue for Upload (StoreAndForwardQueue)
    Input: Events
    Output: Queued events (SQLite)
    ↓
12. Backend Upload (HTTP POST)
    Input: Event JSON
    Output: Upload status
```

### Data Enrichment Through Pipeline

Each stage adds metadata to the data:

1. **Frame Capture**: Adds camera_id, timestamp
2. **Object Detection**: Adds bbox, confidence, class_name
3. **Tracking**: Adds track_id (persistent identity)
4. **PPE Detection**: Adds PPE compliance status per person
5. **Rule Evaluation**: Adds violation details, severity
6. **Event Generation**: Adds event_id, file paths, status

### Parallel Processing

Multiple detection modules can run in parallel:
- PPE Detection (per person)
- Vehicle Detection
- Smoke/Fire Detection

Results are collected and combined in Rule Evaluation.

### Temporal Context

Several modules maintain temporal context:
- **Tracker**: Maintains track history (position, velocity)
- **Smoke/Fire Detector**: Maintains frame buffer (10 frames)
- **Rule Engine**: Maintains temporal smoothing history (5 frames)
- **Frame Buffer**: Maintains recent frames (30 seconds)

---

## Performance Metrics

### FPS Tracking

The system tracks FPS at multiple levels:

1. **Per-Camera FPS**: Frames processed per second per camera
2. **Per-Module FPS**: Processing rate for each module
   - Object Detection FPS
   - Tracking FPS
   - PPE Detection FPS
   - Vehicle Detection FPS
   - Rule Evaluation FPS
3. **System FPS**: Overall frame processing rate

### Processing Time Breakdown

Each frame's processing time is broken down by stage:
- Frame capture time
- Object detection time
- Tracking time
- PPE detection time
- Vehicle detection time
- Smoke/fire detection time
- Rule evaluation time
- Event creation time
- Total processing time

See `edge/utils/fps_tracker.py` for detailed implementation.

---

## Error Handling and Edge Cases

### Frame Processing Errors

- **Missing frame**: Skip and log error
- **Detection failure**: Continue with empty detection list
- **Tracking failure**: Continue without track IDs
- **Rule evaluation error**: Log and continue with other rules

### Data Consistency

- Track IDs are maintained across frames until track expires
- PPE compliance is tracked per (track_id, zone_id) pair
- Rule violations respect cooldown periods
- Events are queued even if backend is unavailable (store-and-forward)

### Resource Management

- Frame buffer has maximum size (prevents memory overflow)
- Track storage cleaned periodically (removes stale tracks)
- Event queue has maximum size (prevents disk overflow)
- Failed uploads are retried with exponential backoff

---

## Summary

The Safety Compliance System processes video frames through a multi-stage pipeline, with each stage transforming and enriching the data:

1. **Capture**: Raw frames from cameras
2. **Detection**: Objects detected in frames
3. **Tracking**: Persistent identities assigned
4. **Classification**: PPE, vehicles, hazards identified
5. **Evaluation**: Rules checked against detections
6. **Generation**: Events created from violations
7. **Storage**: Events queued and uploaded

Each stage maintains its own data structures while building upon previous results, creating a comprehensive safety monitoring system.

