# Comprehensive Module Documentation and Data Flow Guide

**Version:** 1.0  
**Last Updated:** 2024  
**Purpose:** Complete reference for understanding and modifying every module, configuration parameter, and data flow in the Safety Compliance System

---

## Table of Contents

1. [System Architecture Overview](#system-architecture-overview)
2. [Configuration Parameters - Complete Reference](#configuration-parameters-complete-reference)
3. [Module Documentation](#module-documentation)
   - [Main Application (`edge/app/main.py`)](#main-application-edgeappmainpy)
   - [Camera Manager (`edge/app/camera_manager.py`)](#camera-manager-edgeappcamera_managerpy)
   - [Object Detector (`edge/detectors/object_detector.py`)](#object-detector-edgedetectorsobject_detectorpy)
   - [PPE Detector (`edge/detectors/ppe_detector.py`)](#ppe-detector-edgedetectorsppe_detectorpy)
   - [Vehicle Detector (`edge/detectors/vehicle_detector.py`)](#vehicle-detector-edgedetectorsvehicle_detectorpy)
   - [Smoke/Fire Detector (`edge/detectors/smoke_fire_detector.py`)](#smokefire-detector-edgedetectorssmoke_fire_detectorpy)
   - [Hand Detector (`edge/detectors/hand_detector.py`)](#hand-detector-edgedetectorshand_detectorpy)
   - [Food Detector (`edge/detectors/food_detector.py`)](#food-detector-edgedetectorsfood_detectorpy)
   - [Glove Detector (`edge/detectors/glove_detector.py`)](#glove-detector-edgedetectorsglove_detectorpy)
   - [Frame Buffer (`edge/buffering/frame_buffer.py`)](#frame-buffer-edgebufferingframe_bufferpy)
   - [Event Buffer (`edge/buffering/event_buffer.py`)](#event-buffer-edgebufferingevent_bufferpy)
   - [Frame Batch Queue (`edge/buffering/frame_batch_queue.py`)](#frame-batch-queue-edgebufferingframe_batch_queuepy)
   - [Multi-Object Tracker (`edge/tracking/bytetrack.py`)](#multi-object-tracker-edgetrackingbytetrackpy)
   - [Rule Engine (`edge/rules/rule_engine.py`)](#rule-engine-edgerulesrule_enginepy)
   - [Alarm Scheduler (`edge/rules/alarm_scheduler.py`)](#alarm-scheduler-edgerulesalarm_schedulerpy)
   - [Cooldown Manager (`edge/rules/cooldown_manager.py`)](#cooldown-manager-edgerulescooldown_managerpy)
   - [Zone Manager (`edge/rules/zone_rules.py`)](#zone-manager-edgeruleszone_rulespy)
   - [Proximity Detector (`edge/rules/proximity_rules.py`)](#proximity-detector-edgerulesproximity_rulespy)
   - [Schedule Manager (`edge/rules/schedule_rules.py`)](#schedule-manager-edgerulesschedule_rulespy)
   - [Store and Forward Queue (`edge/device_agent/connectivity.py`)](#store-and-forward-queue-edgedevice_agentconnectivitypy)
   - [Kafka Producer (`edge/device_agent/kafka_producer.py`)](#kafka-producer-edgedevice_agentkafka_producerpy)
   - [FPS Tracker (`edge/utils/fps_tracker.py`)](#fps-tracker-edgeutilsfps_trackerpy)
   - [Distance Estimator (`edge/calibration/homography.py`)](#distance-estimator-edgecalibrationhomographypy)
4. [Data Flow Diagrams](#data-flow-diagrams)
5. [Configuration Parameter Flow Map](#configuration-parameter-flow-map)
6. [Modification Guide](#modification-guide)

---

## System Architecture Overview

The Safety Compliance System is an edge-based video analytics platform that:
- Captures video streams from multiple cameras
- Detects persons, vehicles, PPE, and hazards
- Tracks objects across frames
- Evaluates safety rules
- Generates events and alarms
- Uploads events to backend services

### High-Level Data Flow

```
Camera Streams
    ↓
Camera Manager (captures frames)
    ↓
Frame Buffer (stores recent frames)
    ↓
Object Detector (detects persons, vehicles)
    ↓
Multi-Object Tracker (tracks objects)
    ↓
PPE/Vehicle/Smoke-Fire Detectors (specialized detection)
    ↓
Rule Engine (evaluates safety rules)
    ↓
Alarm Scheduler (schedules periodic/pre/post-event alarms)
    ↓
Event Buffer (creates events)
    ↓
Store-and-Forward Queue (queues for upload)
    ↓
Kafka/HTTP Upload (sends to backend)
```

---

## Configuration Parameters - Complete Reference

### Configuration File: `configs/edge/example_edge_config.yaml`

This section maps every configuration parameter to its usage in code.

#### 1. Device Configuration

**Location in Config:**
```yaml
device:
  device_id: "edge_node_001"
  name: "Warehouse Edge Node"
  site_id: "site_001"
  backend_url: "http://localhost:8001"
  disable_backend_upload: false  # Optional
```

**Code Location:** `edge/app/main.py`

**Data Flow:**
- **`device_id`**: 
  - Used in: `edge/app/main.py:323` (Kafka client_id)
  - Used in: Event payloads for identification
  - Access: `device_config.get('device_id', 'edge_node_001')`

- **`name`**: 
  - Used in: Logging and event metadata
  - Access: `device_config.get('name', '')`

- **`site_id`**: 
  - Used in: Event payloads for site identification
  - Access: `device_config.get('site_id', '')`

- **`backend_url`**: 
  - Used in: `edge/app/main.py:342, 350, 1250` (HTTP upload endpoint)
  - Used in: Connectivity monitor health check URL
  - Access: `device_config.get('backend_url', 'http://localhost:8001')`
  - Flow: `device_config` → `ConnectivityMonitor` → Health check endpoint
  - Flow: `device_config` → `_upload_event()` → HTTP POST to `{backend_url}/api/events`

- **`disable_backend_upload`**: 
  - Used in: `edge/app/main.py:342-344`
  - If `True`: Sets dummy upload handler that always returns success
  - Access: `device_config.get('disable_backend_upload', False)`

#### 2. Kafka Configuration

**Location in Config:**
```yaml
kafka:
  enabled: false
  bootstrap_servers: "localhost:9092"
  topic: "safety-events"
  acks: "all"
  retries: 3
```

**Code Location:** `edge/app/main.py:314-332`, `edge/device_agent/kafka_producer.py`

**Data Flow:**
- **`enabled`**: 
  - Used in: `edge/app/main.py:316` - Controls Kafka producer initialization
  - If `False`: `kafka_producer = None`, falls back to HTTP
  - Access: `kafka_config.get('enabled', False)`

- **`bootstrap_servers`**: 
  - Used in: `edge/app/main.py:321` → `KafkaEventProducer.__init__()`
  - Flow: Config → `KafkaEventProducer` → Kafka client connection
  - Access: `kafka_config.get('bootstrap_servers', 'localhost:9092')`

- **`topic`**: 
  - Used in: `edge/app/main.py:322` → `KafkaEventProducer.__init__()`
  - Flow: Config → `KafkaEventProducer.topic` → `publish_event()` → Kafka topic
  - Access: `kafka_config.get('topic', 'safety-events')`

- **`acks`**: 
  - Used in: `edge/app/main.py:325` → `KafkaEventProducer.__init__()`
  - Controls Kafka acknowledgment mode ('all', '1', '0')
  - Access: `kafka_config.get('acks', 'all')`

- **`retries`**: 
  - Used in: `edge/app/main.py:326` → `KafkaEventProducer.__init__()`
  - Number of retry attempts for failed publishes
  - Access: `kafka_config.get('retries', 3)`

#### 3. General Settings

**Location in Config:**
```yaml
max_cameras: 8
target_fps: 15
frame_buffer_seconds: 30
pixels_per_meter: 50
```

**Data Flow:**

- **`max_cameras`**: 
  - Used in: `edge/app/main.py:194` → `CameraManager.__init__(max_cameras=...)`
  - Limits number of cameras that can be added
  - Access: `self.config.get('max_cameras', 16)`
  - Code: `CameraManager(max_cameras=self.config.get('max_cameras', 16))`

- **`target_fps`**: 
  - Used in: `edge/app/main.py:173` → `MultiCameraFrameBuffer(default_fps=...)`
  - Used in: Camera config `target_fps` (per-camera override)
  - Default FPS for frame buffer calculations
  - Access: `self.config.get('target_fps', 15)`
  - Flow: Config → `MultiCameraFrameBuffer` → `CircularFrameBuffer.target_fps` → Frame buffer size calculation

- **`frame_buffer_seconds`**: 
  - Used in: `edge/app/main.py:172` → `MultiCameraFrameBuffer(default_duration_seconds=...)`
  - Duration of frames to keep in buffer (for video clip generation)
  - Access: `self.config.get('frame_buffer_seconds', 30)`
  - Flow: Config → `MultiCameraFrameBuffer` → `CircularFrameBuffer.max_duration_seconds` → Buffer size = `duration * fps`

- **`pixels_per_meter`**: 
  - Used in: `edge/app/main.py:256` → `ProximityDetector(default_pixels_per_meter=...)`
  - Used for distance estimation in proximity detection
  - Access: `self.config.get('pixels_per_meter', 50)`
  - Flow: Config → `ProximityDetector` → Distance calculations for proximity rules

#### 4. Video Clip Settings

**Location in Config:**
```yaml
enable_video_clips: true
pre_event_seconds: 5
post_event_seconds: 5
clip_output_dir: "/tmp/event_clips"
```

**Data Flow:**

- **`enable_video_clips`**: 
  - Used in: `edge/app/main.py:312` → `EventBuffer(enable_video_clips=...)`
  - Controls whether video clips are generated for events
  - Access: `self.config.get('enable_video_clips', True)`
  - Flow: Config → `EventBuffer` → Video clip generation logic

- **`pre_event_seconds`**: 
  - Used in: `edge/app/main.py:310` → `EventBuffer(pre_event_seconds=...)`
  - Used in: `edge/app/main.py:922, 1018` (video clip frame capture)
  - Seconds of video before event timestamp to include in clip
  - Access: `self.config.get('pre_event_seconds', 5)`
  - Flow: Config → `EventBuffer` → `get_clip_frames(pre_seconds=...)` → Frame buffer retrieval

- **`post_event_seconds`**: 
  - Used in: `edge/app/main.py:311` → `EventBuffer(post_event_seconds=...)`
  - Used in: `edge/app/main.py:922, 1018` (video clip frame capture)
  - Seconds of video after event timestamp to include in clip
  - Access: `self.config.get('post_event_seconds', 5)`
  - Flow: Config → `EventBuffer` → `get_clip_frames(post_seconds=...)` → Frame buffer retrieval

- **`clip_output_dir`**: 
  - Used in: `edge/app/main.py:305` → `VideoEncoder(output_dir=...)`
  - Directory where video clips are saved
  - Access: `self.config.get('clip_output_dir', '/tmp/event_clips')`
  - Flow: Config → `VideoEncoder` → Video file writing

#### 5. Queue Settings

**Location in Config:**
```yaml
queue_db_path: "/tmp/event_queue.db"
max_queue_size: 10000
```

**Data Flow:**

- **`queue_db_path`**: 
  - Used in: `edge/app/main.py:338` → `StoreAndForwardQueue(db_path=...)`
  - SQLite database path for persistent event queue
  - Access: `self.config.get('queue_db_path', '/tmp/event_queue.db')`
  - Flow: Config → `StoreAndForwardQueue` → SQLite database initialization → Event persistence

- **`max_queue_size`**: 
  - Used in: `edge/app/main.py:339` → `StoreAndForwardQueue(max_queue_size=...)`
  - Maximum number of events to store in queue
  - Access: `self.config.get('max_queue_size', 10000)`
  - Flow: Config → `StoreAndForwardQueue` → Queue size check in `enqueue()` → Event dropping if exceeded

#### 6. Alarm Settings

**Location in Config:**
```yaml
alarms:
  periodic_interval_seconds: 4.0
  pre_event_seconds: 0.5
  post_event_seconds: 0.5
  enabled: true
```

**Data Flow:**

- **`enabled`**: 
  - Used in: `edge/app/main.py:366` → Controls `AlarmScheduler` initialization
  - If `False`: `alarm_scheduler = None`
  - Access: `alarm_config.get('enabled', True)`

- **`periodic_interval_seconds`**: 
  - Used in: `edge/app/main.py:368` → `AlarmScheduler(periodic_interval_seconds=...)`
  - Interval between periodic alarms while violation is active
  - Access: `alarm_config.get('periodic_interval_seconds', 4.0)`
  - Flow: Config → `AlarmScheduler` → `_periodic_alarm_loop()` → Alarm timing

- **`pre_event_seconds`**: 
  - Used in: `edge/app/main.py:369` → `AlarmScheduler(pre_event_seconds=...)`
  - Seconds before event to send pre-event alarm
  - Access: `alarm_config.get('pre_event_seconds', 0.5)`
  - Flow: Config → `AlarmScheduler` → `schedule_pre_event_alarm()` → Alarm time = `event_timestamp - pre_event_seconds`

- **`post_event_seconds`**: 
  - Used in: `edge/app/main.py:370` → `AlarmScheduler(post_event_seconds=...)`
  - Seconds after event to send post-event alarm
  - Access: `alarm_config.get('post_event_seconds', 0.5)`
  - Flow: Config → `AlarmScheduler` → `schedule_post_event_alarm()` → Alarm time = `event_timestamp + post_event_seconds`

#### 7. Tracker Settings

**Location in Config:**
```yaml
tracker_max_age: 30
tracker_min_hits: 3
```

**Data Flow:**

- **`tracker_max_age`**: 
  - Used in: `edge/app/main.py:246` → `MultiObjectTracker(max_age=...)`
  - Maximum frames to keep a lost track before removing it
  - Access: `self.config.get('tracker_max_age', 30)`
  - Flow: Config → `MultiObjectTracker` → Track lifecycle management

- **`tracker_min_hits`**: 
  - Used in: `edge/app/main.py:247` → `MultiObjectTracker(min_hits=...)`
  - Minimum detections before a track is confirmed
  - Access: `self.config.get('tracker_min_hits', 3)`
  - Flow: Config → `MultiObjectTracker` → Track confirmation logic

#### 8. Detection Settings

**Location in Config:**
```yaml
detection:
  device: "cpu"  # or "cuda"
  confidence_threshold: 0.5
  object_model: "models/yolov8n.pt"
  ppe_model: "models/ppe_detector.pt"
  smoke_fire_model: "models/smoke_fire.pt"
  enable_ppe: true
  enable_vehicle: true
  enable_smoke_fire: true
  vehicle_classes:
    - forklift
    - truck
    - loader
    - pallet_jack
  default_ppe_required:
    - hardhat
    - vest
  temporal_window: 10
```

**Data Flow:**

- **`device`**: 
  - Used in: `edge/app/main.py:216, 225, 231, 238` (all detector initializations)
  - Used in: `edge/app/main.py:1234` (Kafka metadata)
  - Device for model inference ('cpu' or 'cuda')
  - Access: `detection_config.get('device', 'cpu')`
  - Flow: Config → All detectors → Model device placement → Inference execution

- **`confidence_threshold`**: 
  - Used in: `edge/app/main.py:221` → `ObjectDetector(confidence_threshold=...)`
  - Minimum confidence for object detections
  - Access: `detection_config.get('confidence_threshold', 0.5)`
  - Flow: Config → `ObjectDetector` → Detection filtering

- **`object_model`**: 
  - Used in: `edge/app/main.py:220` → `ObjectDetector(model_path=...)`
  - Path to YOLO object detection model
  - Access: `detection_config.get('object_model', 'yolov8n.pt')`
  - Flow: Config → `ObjectDetector` → Model loading → Detection inference

- **`ppe_model`**: 
  - Used in: `edge/app/main.py:227` → `PPEDetector(model_path=...)`
  - Path to PPE detection model
  - Access: `detection_config.get('ppe_model', 'models/ppe_detector.pt')`
  - Flow: Config → `PPEDetector` → Model loading → PPE detection

- **`smoke_fire_model`**: 
  - Used in: `edge/app/main.py:240` → `SmokeFireDetector(model_path=...)`
  - Path to smoke/fire detection model
  - Access: `detection_config.get('smoke_fire_model', 'models/smoke_fire.pt')`
  - Flow: Config → `SmokeFireDetector` → Model loading → Smoke/fire detection

- **`enable_ppe`**: 
  - Used in: `edge/app/main.py:224` → Controls `PPEDetector` initialization
  - If `False`: `ppe_detector = None`
  - Access: `detection_config.get('enable_ppe', True)`

- **`enable_vehicle`**: 
  - Used in: `edge/app/main.py:230` → Controls `VehicleDetector` initialization
  - If `False`: `vehicle_detector = None`
  - Access: `detection_config.get('enable_vehicle', True)`

- **`enable_smoke_fire`**: 
  - Used in: `edge/app/main.py:236` → Controls `SmokeFireDetector` initialization
  - If `False`: `smoke_fire_detector = None`
  - Access: `detection_config.get('enable_smoke_fire', True)`

- **`vehicle_classes`**: 
  - Used in: `edge/app/main.py:234` → `VehicleDetector(enabled_classes=...)`
  - List of vehicle classes to detect
  - Access: `detection_config.get('vehicle_classes', ['forklift', 'truck'])`
  - Flow: Config → `VehicleDetector` → Class filtering

- **`default_ppe_required`**: 
  - Used in: `edge/app/main.py:228` → `PPEDetector(default_required_ppe=...)`
  - Default PPE requirements when no zone-specific requirements
  - Access: `detection_config.get('default_ppe_required', ['hardhat', 'vest'])`
  - Flow: Config → `PPEDetector` → PPE compliance checking

- **`temporal_window`**: 
  - Used in: `edge/app/main.py:241` → `SmokeFireDetector(temporal_window=...)`
  - Number of frames to consider for temporal smoke/fire detection
  - Access: `detection_config.get('temporal_window', 10)`
  - Flow: Config → `SmokeFireDetector` → Temporal analysis

#### 9. Camera Configurations

**Location in Config:**
```yaml
cameras:
  - camera_id: "cam_001"
    rtsp_url: "data/input_videos/1.mp4"
    name: "Loading Dock Camera"
    location: "Loading Dock A"
    enabled: true
    target_fps: 15
    ppe_required:
      - hardhat
      - vest
      - boots
    zones:
      - loading_zone_a
```

**Data Flow:**

- **`camera_id`**: 
  - Used in: `edge/app/main.py:201` → `CameraConfig(camera_id=...)`
  - Unique identifier for camera
  - Access: `cam_config['camera_id']`
  - Flow: Config → `CameraConfig` → `CameraManager` → Frame callbacks → Event identification

- **`rtsp_url`**: 
  - Used in: `edge/app/main.py:202` → `CameraConfig(rtsp_url=...)`
  - RTSP stream URL or local video file path
  - Access: `cam_config['rtsp_url']`
  - Flow: Config → `CameraConfig` → `CameraStream` → OpenCV VideoCapture → Frame capture

- **`name`**: 
  - Used in: `edge/app/main.py:203` → `CameraConfig(name=...)`
  - Human-readable camera name
  - Access: `cam_config.get('name', '')`
  - Flow: Config → `CameraConfig` → Logging and metadata

- **`location`**: 
  - Used in: `edge/app/main.py:204` → `CameraConfig(location=...)`
  - Physical location description
  - Access: `cam_config.get('location', '')`
  - Flow: Config → `CameraConfig` → Event metadata

- **`enabled`**: 
  - Used in: `edge/app/main.py:206` → `CameraConfig(enabled=...)`
  - Whether camera is enabled
  - Access: `cam_config.get('enabled', True)`
  - Flow: Config → `CameraConfig` → `CameraManager.start_all()` → Camera activation

- **`target_fps`**: 
  - Used in: `edge/app/main.py:207` → `CameraConfig(target_fps=...)`
  - Target frame rate for this camera (overrides global `target_fps`)
  - Access: `cam_config.get('target_fps', 15)`
  - Flow: Config → `CameraConfig` → `CameraStream` → Frame rate control

- **`ppe_required`**: 
  - Used in: `edge/app/main.py:208` → `CameraConfig(ppe_required=...)`
  - Camera-specific PPE requirements (overrides default)
  - Access: `cam_config.get('ppe_required', [])`
  - Flow: Config → `CameraConfig` → `_camera_config_cache` → PPE checking

- **`zones`**: 
  - Used in: `edge/app/main.py:209` → `CameraConfig(zones_enabled=...)`
  - List of zone IDs enabled for this camera
  - Access: `cam_config.get('zones', [])`
  - Flow: Config → `CameraConfig` → Zone filtering

#### 10. Rules Configuration

**Location in Config:**
```yaml
rules:
  zones:
    - id: "loading_zone_a"
      name: "Loading Zone A"
      polygon: [[0.1, 0.2], [0.5, 0.2], [0.5, 0.8], [0.1, 0.8]]
      type: "loading"
      ppe_required: ["hardhat", "vest", "boots"]
      vehicles_allowed: ["forklift", "pallet_jack"]
  rules:
    - id: "ppe_hardhat_required"
      name: "Hardhat Required in All Zones"
      conditions:
        - type: "ppe_missing"
          parameters:
            items: ["hardhat"]
      severity: "high"
      cooldown_seconds: 300
      enabled: true
```

**Data Flow:**

- **Zone `id`**: 
  - Used in: `edge/app/main.py:264` → `Zone(id=...)`
  - Unique zone identifier
  - Access: `zone_data['id']`
  - Flow: Config → `Zone` → `ZoneManager` → Zone lookup

- **Zone `polygon`**: 
  - Used in: `edge/app/main.py:266` → `Zone(polygon=...)`
  - Normalized coordinates [0-1] defining zone area
  - Access: `zone_data['polygon']`
  - Flow: Config → `Zone` → Point-in-polygon testing → Zone detection

- **Zone `type`**: 
  - Used in: `edge/app/main.py:267` → `Zone(zone_type=ZoneType(...))`
  - Zone type: "loading", "restricted", "hazardous", "pedestrian"
  - Access: `zone_data.get('type', 'restricted')`
  - Flow: Config → `Zone` → Rule evaluation context

- **Zone `ppe_required`**: 
  - Used in: `edge/app/main.py:268` → `Zone(ppe_required=...)`
  - Zone-specific PPE requirements
  - Access: `zone_data.get('ppe_required', [])`
  - Flow: Config → `Zone` → PPE compliance checking

- **Zone `vehicles_allowed`**: 
  - Used in: `edge/app/main.py:269` → `Zone(vehicles_allowed=...)`
  - Vehicle classes allowed in zone
  - Access: `zone_data.get('vehicles_allowed', [])`
  - Flow: Config → `Zone` → Vehicle rule evaluation

- **Rule `id`**: 
  - Used in: `edge/app/main.py:291` → `Rule(id=...)`
  - Unique rule identifier
  - Access: `rule_data['id']`
  - Flow: Config → `Rule` → `RuleEngine` → Violation identification

- **Rule `conditions`**: 
  - Used in: `edge/app/main.py:283-289` → `RuleCondition` creation
  - List of conditions that must be met
  - Access: `rule_data.get('conditions', [])`
  - Flow: Config → `RuleCondition` → `Rule` → `RuleEngine.evaluate()` → Condition checking

- **Rule `severity`**: 
  - Used in: `edge/app/main.py:294` → `Rule(severity=RuleSeverity(...))`
  - Severity level: "critical", "high", "medium", "low", "info"
  - Access: `rule_data.get('severity', 'medium')`
  - Flow: Config → `Rule` → `RuleViolation` → Event severity

- **Rule `cooldown_seconds`**: 
  - Used in: `edge/app/main.py:296` → `Rule(cooldown_seconds=...)`
  - Used in: `edge/rules/rule_engine.py` → `CooldownManager.set_rule_cooldown()`
  - Cooldown period between rule violations
  - Access: `rule_data.get('cooldown_seconds', 300)`
  - Flow: Config → `Rule` → `CooldownManager` → Violation suppression

- **Rule `enabled`**: 
  - Used in: `edge/app/main.py:298` → `Rule(enabled=...)`
  - Whether rule is active
  - Access: `rule_data.get('enabled', True)`
  - Flow: Config → `Rule` → `RuleEngine.evaluate()` → Rule skipping if disabled

#### 11. Schedule Definitions

**Location in Config:**
```yaml
schedules:
  - id: "work_hours"
    name: "Standard Work Hours"
    time_windows:
      - start_time: "08:00"
        end_time: "17:00"
        days: [0, 1, 2, 3, 4]  # Mon-Fri
    enabled: true
```

**Data Flow:**

- **Schedule `id`**: 
  - Used in: `edge/rules/schedule_rules.py` → Schedule identification
  - Unique schedule identifier
  - Flow: Config → `ScheduleManager` → Rule schedule checking

- **Schedule `time_windows`**: 
  - Used in: `edge/rules/schedule_rules.py` → Time window parsing
  - List of time windows with start/end times and days
  - Flow: Config → `ScheduleManager` → Active schedule checking

- **Schedule `enabled`**: 
  - Used in: `edge/rules/schedule_rules.py` → Schedule activation
  - Whether schedule is active
  - Flow: Config → `ScheduleManager` → Schedule evaluation

#### 12. Logging Configuration

**Location in Config:**
```yaml
logging:
  level: "INFO"
  file: "logs/edge_node.log"
  max_size_mb: 100
  backup_count: 5
```

**Data Flow:**

- **`level`**: 
  - Used in: Logging configuration (if implemented)
  - Logging level: "DEBUG", "INFO", "WARNING", "ERROR"
  - Access: `self.config.get('logging', {}).get('level', 'INFO')`

- **`file`**: 
  - Used in: Logging file handler configuration
  - Log file path
  - Access: `self.config.get('logging', {}).get('file', 'logs/edge_node.log')`

- **`max_size_mb`**: 
  - Used in: Log file rotation
  - Maximum log file size in MB
  - Access: `self.config.get('logging', {}).get('max_size_mb', 100)`

- **`backup_count`**: 
  - Used in: Log file rotation
  - Number of backup log files to keep
  - Access: `self.config.get('logging', {}).get('backup_count', 5)`

---

## Module Documentation

### Main Application (`edge/app/main.py`)

**Purpose:** Main orchestrator for the entire edge application. Manages all components, processes frames, evaluates rules, generates events, and handles alarms.

**Key Classes:**

#### `SafetyComplianceEdge`

**Location:** `edge/app/main.py:28`

**Initialization Parameters:**
- `config_path: str` - Path to YAML configuration file
- `debug: bool = False` - Enable debug logging
- `events_json_path: Optional[str] = None` - Path for JSON event export
- `video_output_dir: Optional[str] = None` - Directory for annotated videos
- `video_clip_duration: float = 1.0` - Duration of video clips in seconds

**Key Methods:**

1. **`__init__(config_path, debug, events_json_path, video_output_dir, video_clip_duration)`**
   - **Lines:** 34-133
   - **Purpose:** Initialize application, load config, set up logging
   - **Config Access:**
     - `self.config = self._load_config(config_path)` - Loads entire config
   - **Modification Points:**
     - Line 48: Config loading
     - Lines 100-115: Debug logging setup
     - Lines 118-131: Output directory setup

2. **`_load_config(config_path: str) -> Dict`**
   - **Lines:** 135-138
   - **Purpose:** Load YAML configuration file
   - **Code:**
     ```python
     def _load_config(self, config_path: str) -> Dict:
         with open(config_path, 'r') as f:
             return yaml.safe_load(f)
     ```
   - **Modification:** Change YAML parser, add validation, add config merging

3. **`initialize()`**
   - **Lines:** 140-381
   - **Purpose:** Initialize all system components
   - **Component Initialization Order:**
     1. Frame buffer (line 171-174)
     2. Batch queue (if enabled, lines 177-189)
     3. Camera manager (lines 192-195)
     4. Cameras from config (lines 198-211)
     5. Object detector (lines 216-220)
     6. PPE detector (if enabled, lines 223-228)
     7. Vehicle detector (if enabled, lines 230-234)
     8. Smoke/fire detector (if enabled, lines 236-241)
     9. Tracker (lines 243-246)
     10. Zone manager (line 249)
     11. Schedule manager (line 250)
     12. Proximity detector (lines 254-257)
     13. Zones from config (lines 260-271)
     14. Rule engine (lines 274-278)
     15. Rules from config (lines 281-299)
     16. Event buffer (lines 302-311)
     17. Kafka producer (if enabled, lines 314-332)
     18. Upload queue (lines 335-338)
     19. Upload handler (lines 341-346)
     20. Connectivity monitor (lines 349-353)
     21. FPS tracker (lines 356-361)
     22. Alarm scheduler (lines 365-377)
   - **Modification Points:**
     - Add new component initialization
     - Change initialization order
     - Add component validation

4. **`_on_frame(camera_id: str, frame, timestamp: float)`**
   - **Lines:** 364-456
   - **Purpose:** Callback for new frames from camera manager
   - **Data Flow:**
     - Receives frame from `CameraManager`
     - Adds frame to `FrameBuffer` (line 387)
     - Submits frame to processing thread pool (line 395-400)
   - **Modification Points:**
     - Line 387: Frame buffer addition
     - Lines 395-400: Thread pool submission
     - Add frame preprocessing
     - Add frame filtering

5. **`_process_frame(camera_id: str, frame, timestamp: float)`**
   - **Lines:** 458-695
   - **Purpose:** Process single frame through detection pipeline
   - **Processing Steps:**
     1. Object detection (lines 500-520)
     2. Tracking (lines 523-560)
     3. Vehicle detection (if enabled, lines 563-580)
     4. Person filtering (lines 583-590)
     5. PPE detection (lines 593-614)
     6. Smoke/fire detection (lines 617-631)
     7. Rule evaluation (lines 634-660)
     8. Violation registration with alarm scheduler (lines 662-675)
     9. Event creation (lines 678-686)
     10. Cleanup (lines 688-691)
   - **Modification Points:**
     - Add new detection steps
     - Change processing order
     - Add custom filtering
     - Modify rule evaluation logic

6. **`_create_event(camera_id: str, violation, current_frame=None, frame_timestamp=None)`**
   - **Lines:** 873-1151
   - **Purpose:** Create event from rule violation
   - **Steps:**
     1. Create event in `EventBuffer` (lines 882-890)
     2. Queue event for upload (lines 893-900)
     3. Schedule pre/post-event alarms (lines 903-930)
     4. Register violation for periodic alarms (lines 932-940)
     5. Export to JSON (if enabled, lines 905)
     6. Schedule video generation (lines 908-1151)
   - **Modification Points:**
     - Line 882-890: Event creation
     - Lines 903-930: Alarm scheduling
     - Lines 908-1151: Video generation
     - Add custom event processing

7. **`_send_alarm(track_id, rule_id, camera_id, violation_details, alarm_type)`**
   - **Lines:** 1175-1222
   - **Purpose:** Callback to send alarm from alarm scheduler
   - **Steps:**
     1. Create alarm event payload (lines 1188-1206)
     2. Queue alarm for upload (lines 1209-1217)
   - **Modification Points:**
     - Line 1192-1206: Alarm payload structure
     - Lines 1209-1217: Upload queueing
     - Add custom alarm processing

8. **`_upload_event(event) -> bool`**
   - **Lines:** 1224-1267
   - **Purpose:** Upload event to backend via Kafka or HTTP
   - **Flow:**
     1. Try Kafka if enabled (lines 1108-1121)
     2. Fallback to HTTP (lines 1124-1143)
   - **Modification Points:**
     - Lines 1108-1121: Kafka upload logic
     - Lines 1124-1143: HTTP upload logic
     - Add custom upload handlers

9. **`start()`**
   - **Lines:** 1268-1304
   - **Purpose:** Start all components
   - **Steps:**
     1. Start event buffer (line 1159)
     2. Start upload queue worker (line 1160)
     3. Start connectivity monitor (line 1161)
     4. Start alarm scheduler (if enabled, lines 1164-1166)
     5. Start camera manager (line 1168)
     6. Start batch processing worker (if enabled, lines 1165-1173)
   - **Modification Points:**
     - Add component startup
     - Change startup order

10. **`stop()`**
    - **Lines:** 1305-1357
    - **Purpose:** Stop all components gracefully
    - **Steps:**
      1. Stop alarm scheduler (lines 1183-1184)
      2. Stop batch processing (lines 1186-1189)
      3. Wait for video threads (lines 1190-1204)
      4. Stop camera manager (lines 1206-1207)
      5. Stop upload queue (line 1209)
      6. Stop connectivity monitor (line 1210)
      7. Stop event buffer (line 1211)
      8. Shutdown thread pool (lines 1213-1216)
    - **Modification Points:**
      - Add component shutdown
      - Change shutdown order

**Configuration Parameter Usage:**

All configuration parameters are accessed via `self.config.get('key', default)` pattern. See [Configuration Parameters - Complete Reference](#configuration-parameters-complete-reference) for detailed mapping.

**Data Structures:**

- `self.config: Dict` - Loaded configuration dictionary
- `self._active_track_ids: Set[int]` - Currently active track IDs
- `self._events_list: List[Dict]` - Events for JSON export
- `self._video_threads: List[threading.Thread]` - Active video generation threads

**Threading:**

- `self._frame_executor: ThreadPoolExecutor` - Thread pool for frame processing (4 workers)
- `self._batch_processing_thread: threading.Thread` - Batch processing worker thread
- Video generation threads - Created per event, tracked in `self._video_threads`

**Modification Guide:**

To modify frame processing:
1. Edit `_process_frame()` method (lines 458-695)
2. Add detection steps before/after existing steps
3. Modify rule evaluation logic
4. Change event creation logic

To modify event handling:
1. Edit `_create_event()` method (lines 873-1151)
2. Modify alarm scheduling (lines 903-940)
3. Change video generation (lines 908-1151)
4. Add custom event processing

To modify upload logic:
1. Edit `_upload_event()` method (lines 1224-1267)
2. Add new upload channels
3. Modify retry logic
4. Change payload format

---

### Camera Manager (`edge/app/camera_manager.py`)

**Purpose:** Manages multiple camera streams, handles RTSP connections, frame capture, and reconnection logic.

**Key Classes:**

#### `CameraManager`

**Location:** `edge/app/camera_manager.py`

**Initialization:**
```python
CameraManager(
    frame_callback: Callable[[str, np.ndarray, float], None],
    max_cameras: int = 16
)
```

**Key Methods:**

1. **`add_camera(config: CameraConfig, start: bool = True)`**
   - Adds camera to manager
   - Creates `CameraStream` instance
   - Starts stream if `start=True`

2. **`remove_camera(camera_id: str)`**
   - Removes camera from manager
   - Stops stream and cleans up

3. **`start_all()`**
   - Starts all enabled cameras

4. **`stop_all()`**
   - Stops all cameras

**Data Structures:**

- `CameraConfig` - Camera configuration dataclass
- `CameraStatus` - Camera status information
- `CameraState` - Enum for camera states

**Configuration Flow:**

- `max_cameras` from config → `CameraManager.__init__(max_cameras=...)`
- Camera configs from `cameras:` section → `CameraConfig` objects → `CameraManager.add_camera()`

**Modification Points:**

- Line 100-113: Camera start logic
- Line 140-200: Frame capture loop
- Line 200-250: Reconnection logic
- Add custom stream handlers
- Modify frame rate control

---

### Object Detector (`edge/detectors/object_detector.py`)

**Purpose:** Detects objects (persons, vehicles, industrial items) using YOLO models.

**Key Classes:**

#### `ObjectDetector`

**Initialization:**
```python
ObjectDetector(
    model_path: str,
    device: str = 'cpu',
    confidence_threshold: float = 0.5,
    iou_threshold: float = 0.45,
    use_onnx: bool = False
)
```

**Key Methods:**

1. **`detect(frame: np.ndarray) -> List[Dict]`**
   - Detects objects in single frame
   - Returns list of detections with bbox, class, confidence

2. **`detect_batch(frames: List[np.ndarray]) -> List[List[Dict]]`**
   - Batch detection for multiple frames

**Configuration Flow:**

- `detection.device` → `ObjectDetector(device=...)`
- `detection.confidence_threshold` → `ObjectDetector(confidence_threshold=...)`
- `detection.object_model` → `ObjectDetector(model_path=...)`

**Modification Points:**

- Model loading (lines 76-120)
- Detection post-processing
- Custom class filtering
- Batch processing optimization

---

### Alarm Scheduler (`edge/rules/alarm_scheduler.py`)

**Purpose:** Manages periodic alarms and pre/post-event alarms for active violations.

**Key Classes:**

#### `AlarmScheduler`

**Initialization:**
```python
AlarmScheduler(
    periodic_interval_seconds: float = 4.0,
    pre_event_seconds: float = 0.5,
    post_event_seconds: float = 0.5,
    alarm_callback: Optional[Callable] = None
)
```

**Key Methods:**

1. **`register_violation(track_id, rule_id, camera_id, violation_details)`**
   - Registers active violation for periodic alarms
   - Sends immediate alarm for new violations

2. **`clear_violation(track_id, rule_id, camera_id)`**
   - Clears violation when resolved

3. **`schedule_pre_event_alarm(event_timestamp, track_id, rule_id, camera_id, violation_details)`**
   - Schedules alarm before event

4. **`schedule_post_event_alarm(event_timestamp, track_id, rule_id, camera_id, violation_details)`**
   - Schedules alarm after event

5. **`_periodic_alarm_loop()`**
   - Background thread for periodic alarms
   - Checks violations every `check_interval`
   - Sends alarms when `periodic_interval_seconds` elapsed

6. **`_scheduled_alarm_loop()`**
   - Background thread for scheduled alarms
   - Checks scheduled alarms every 50ms
   - Sends alarms when time reached

**Configuration Flow:**

- `alarms.periodic_interval_seconds` → `AlarmScheduler(periodic_interval_seconds=...)`
- `alarms.pre_event_seconds` → `AlarmScheduler(pre_event_seconds=...)`
- `alarms.post_event_seconds` → `AlarmScheduler(post_event_seconds=...)`
- `alarms.enabled` → Controls initialization

**Data Structures:**

- `ActiveViolation` - Tracks active violation with timing
- `ScheduledAlarm` - Scheduled alarm with timestamp

**Modification Points:**

- Line 85-100: Thread startup
- Line 102-150: Violation registration
- Line 200-250: Periodic alarm loop
- Line 250-300: Scheduled alarm loop
- Modify alarm timing logic
- Add custom alarm types

---

### PPE Detector (`edge/detectors/ppe_detector.py`)

**Purpose:** Detects Personal Protective Equipment (PPE) on persons and checks compliance with zone-specific requirements.

**Key Classes:**

#### `PPEDetector`

**Location:** `edge/detectors/ppe_detector.py:33`

**Initialization:**
```python
PPEDetector(
    model_path: str,
    device: str = 'cpu',
    confidence_threshold: float = 0.5,
    default_required_ppe: Optional[List[str]] = None,
    zone_configs: Optional[List[ZonePPEConfig]] = None,
    use_onnx: bool = False
)
```

**Key Methods:**

1. **`check_compliance(frame, person_bbox, zone_ids, track_id) -> Dict`**
   - **Lines:** ~150-250
   - **Purpose:** Check PPE compliance for a person
   - **Returns:** `{compliant: bool, detected_ppe: List[str], violations: List[str], confidence: float}`
   - **Flow:**
     - Extract person ROI from frame
     - Run PPE detection model
     - Get required PPE for zones
     - Compare detected vs required
     - Return compliance status

2. **`_load_model()`**
   - **Lines:** 91-120
   - **Purpose:** Load PPE detection model (YOLO or ONNX)
   - **Modification:** Change model loading logic, add custom models

**Configuration Flow:**

- `detection.ppe_model` → `PPEDetector(model_path=...)`
- `detection.device` → `PPEDetector(device=...)`
- `detection.default_ppe_required` → `PPEDetector(default_required_ppe=...)`
- Camera `ppe_required` → Overrides default for specific camera
- Zone `ppe_required` → Zone-specific requirements

**Data Structures:**

- `PPERequirement` - PPE item requirement configuration
- `ZonePPEConfig` - Zone-specific PPE configuration
- `PPE_CLASSES` - Dictionary of supported PPE classes with metadata

**Modification Points:**

- Line 91-120: Model loading
- Line 150-250: Compliance checking logic
- Line 40-53: PPE class definitions
- Add custom PPE classes
- Modify compliance rules

---

### Vehicle Detector (`edge/detectors/vehicle_detector.py`)

**Purpose:** Detects and classifies vehicles from object detections.

**Key Classes:**

#### `VehicleDetector`

**Initialization:**
```python
VehicleDetector(
    device: str = 'cpu',
    enabled_classes: List[str] = ['forklift', 'truck']
)
```

**Key Methods:**

1. **`detect_from_object_detections(detections: List[Dict]) -> List[Dict]`**
   - Filters object detections for vehicle classes
   - Returns vehicle detections with classification

**Configuration Flow:**

- `detection.enable_vehicle` → Controls initialization
- `detection.vehicle_classes` → `VehicleDetector(enabled_classes=...)`

**Modification Points:**

- Vehicle class filtering
- Custom vehicle classification
- Add new vehicle types

---

### Smoke/Fire Detector (`edge/detectors/smoke_fire_detector.py`)

**Purpose:** Detects smoke and fire using temporal analysis.

**Key Classes:**

#### `SmokeFireDetector`

**Initialization:**
```python
SmokeFireDetector(
    model_path: str,
    device: str = 'cpu',
    temporal_window: int = 10
)
```

**Key Methods:**

1. **`detect(frame: np.ndarray) -> List[Dict]`**
   - Detects smoke/fire in single frame
   - Uses temporal window for stability

**Configuration Flow:**

- `detection.smoke_fire_model` → `SmokeFireDetector(model_path=...)`
- `detection.temporal_window` → `SmokeFireDetector(temporal_window=...)`
- `detection.enable_smoke_fire` → Controls initialization

**Modification Points:**

- Temporal analysis logic
- Detection thresholds
- Alert severity mapping

---

### Hand Detector (`edge/detectors/hand_detector.py`)

**Purpose:** Detects hands in video frames with support for MediaPipe and YOLOv8 models. Provides hand landmarks, pose detection, and handedness information.

**Key Features:**
- **MediaPipe Hands** (default, recommended):
  - Real-time hand detection with 21 key points per hand
  - Hand landmark detection with pixel coordinates
  - Hand pose detection (open/closed fist, pointing, etc.)
  - Handedness detection (left/right hand)
  - Supports up to 2 hands per frame
- **YOLOv8 Hand Detection** (custom trained):
  - Better accuracy for specific use cases
  - Requires custom model training

**Initialization:**
- `config: Dict` - Configuration dictionary with:
  - `model_type: str` - "mediapipe" or "yolov8_hand"
  - `max_hands: int = 2` - Maximum hands to detect
  - `min_detection_confidence: float = 0.5` - Detection confidence threshold
  - `min_tracking_confidence: float = 0.5` - Tracking confidence threshold
  - `use_landmarks: bool = True` - Enable landmark detection (MediaPipe)
  - `model_path: Optional[str]` - Path to YOLOv8 model (if using YOLOv8)

**Methods:**
- `detect(frame: np.ndarray) -> List[Dict]` - Detect hands in frame
  - Returns list of detections with:
    - `bbox: [x_min, y_min, x_max, y_max]` - Bounding box
    - `class: 'hand'` - Detection class
    - `confidence: float` - Detection confidence
    - `handedness: str` - "Left" or "Right" (MediaPipe)
    - `landmarks: mediapipe.framework.formats.landmark_pb2.NormalizedLandmarkList` - MediaPipe landmarks object
    - `landmark_coords: List[Tuple[float, float]]` - Pixel coordinates of 21 landmarks
    - `pose: str` - Hand pose state (e.g., "open", "closed", "pointing")

**Data Flow:**
- Config → `HandDetector.__init__()` → Model initialization
- Frame → `detect()` → Hand detections with landmarks
- Detections → Tracking → Rule evaluation

**PyTorch 2.6+ Compatibility:**
- MediaPipe doesn't require PyTorch
- YOLOv8 uses safe globals for model loading

**Dependencies:**
- `mediapipe==0.10.7` - For MediaPipe hand detection
- `ultralytics` - For YOLOv8 hand detection (optional)

---

### Food Detector (`edge/detectors/food_detector.py`)

**Purpose:** Detects food objects in video frames using GroundingDINO (open-vocabulary) or YOLOv8/YOLOv9 models. Optimized for fast-food items (McDonald's, Burger King, Subway, etc.).

**Key Features:**
- **GroundingDINO** (default, recommended):
  - Open-vocabulary object detection
  - Uses text prompts for food items
  - Excellent for fast-food specific detection
  - Supports custom food prompts
- **YOLOv8/YOLOv9** (fallback):
  - Real-time detection
  - Requires custom food-trained models
- **RT-DETR** (placeholder):
  - Real-time DETR variant

**Initialization:**
- `config: Dict` - Configuration dictionary with:
  - `model_type: str` - "dino" (GroundingDINO), "yolov8_food", "yolov9_food", "rt_detr_food"
  - `model_path: Optional[str]` - Path to model checkpoint (optional for GroundingDINO)
  - `dino_model_name: str = "facebook/detr-resnet-50"` - DINO model name from HuggingFace
  - `food_prompts: str` - Text prompts for GroundingDINO (e.g., "burger . bun . french fries . sandwich")
  - `box_threshold: float = 0.35` - Minimum confidence for box predictions (GroundingDINO)
  - `text_threshold: float = 0.25` - Minimum confidence for text similarity (GroundingDINO)
  - `confidence_threshold: float = 0.5` - General confidence threshold
  - `food_classes: List[str]` - List of food classes to detect
  - `device: str = 'cpu'` - Device ('cuda' or 'cpu')

**Methods:**
- `detect(frame: np.ndarray) -> List[Dict]` - Detect food objects in frame
  - Returns list of detections with:
    - `bbox: [x_min, y_min, x_max, y_max]` - Bounding box
    - `class: str` - Food class name
    - `confidence: float` - Detection confidence
    - `original_class: str` - Original class from model (for debugging)

**Data Flow:**
- Config → `FoodDetector.__init__()` → Model initialization
  - GroundingDINO: Loads from source or pip package
  - YOLOv8: Falls back if GroundingDINO unavailable
- Frame → `detect()` → Food detections
- Detections → Rule evaluation → Violation detection

**PyTorch 2.6+ Compatibility:**
- GroundingDINO checkpoint loading uses `weights_only=False`
- YOLOv8 uses `torch.serialization.add_safe_globals([DetectionModel])`
- Automatic fallback handling

**Dependencies:**
- `groundingdino-py` or source installation (see [INSTALL_GROUNDINGDINO.md](INSTALL_GROUNDINGDINO.md))
- `timm==0.9.12` - For GroundingDINO compatibility (if using source)
- `ultralytics` - For YOLOv8 fallback
- `torch` - PyTorch 2.6+ compatible

**Installation:**
See [INSTALL_GROUNDINGDINO.md](INSTALL_GROUNDINGDINO.md) for detailed installation instructions.

---

### Glove Detector (`edge/detectors/glove_detector.py`)

**Purpose:** Detects whether hands are wearing gloves using binary classification. Supports multiple model architectures for different accuracy/efficiency trade-offs.

**Key Features:**
- **MobileNet v2** (default): Efficient, good for edge devices
- **MobileNet v3**: Better accuracy, still efficient
- **EfficientNet-Lite**: Best accuracy/efficiency trade-off
- **YOLOv8 Glove**: Object detection approach, requires custom training
- Binary classification: gloves vs no gloves
- Hand ROI extraction with padding for better accuracy

**Initialization:**
- `config: Dict` - Configuration dictionary with:
  - `model_type: str` - "mobilenet", "mobilenet_v3", "efficientnet_lite", "yolov8_glove"
  - `model_path: str` - Path to trained glove detection model
  - `confidence_threshold: float = 0.6` - Classification confidence threshold
  - `input_size: int = 224` - Input image size for classification models
  - `device: str = 'cpu'` - Device ('cuda' or 'cpu')

**Methods:**
- `detect_gloves(frame: np.ndarray, hand_bboxes: List[List[float]]) -> List[Dict]` - Detect gloves on hands
  - **Input:**
    - `frame: np.ndarray` - Full frame image
    - `hand_bboxes: List[List[float]]` - List of hand bounding boxes `[x_min, y_min, x_max, y_max]`
  - **Returns:** List of detection results with:
    - `bbox: List[float]` - Hand bounding box
    - `has_gloves: bool` - Whether gloves are detected
    - `confidence: float` - Detection confidence

**Data Flow:**
- Hand detections → `detect_gloves()` → Glove classification
- Results matched to tracked hands using IoU (Intersection over Union)
- Glove status stored in hand tracking data
- Used for rule evaluation (e.g., "gloves_missing" condition)

**Implementation Details:**
- Hand ROI extraction with 10px padding for better context
- Integer coordinate conversion for safe array slicing
- Validation of bbox dimensions after padding/clamping
- Automatic fallback if model not found (returns no gloves)

**Dependencies:**
- `torch` - PyTorch for model inference
- `torchvision` - For MobileNet/EfficientNet models
- `ultralytics` - For YOLOv8 glove detection (optional)

---

### Frame Buffer (`edge/buffering/frame_buffer.py`)

**Purpose:** Circular buffer for storing recent frames for video clip generation.

**Key Classes:**

#### `CircularFrameBuffer`

**Location:** `edge/buffering/frame_buffer.py:26`

**Initialization:**
```python
CircularFrameBuffer(
    camera_id: str,
    max_duration_seconds: float = 30.0,
    target_fps: float = 15.0,
    max_frames: Optional[int] = None
)
```

**Key Methods:**

1. **`add_frame(frame, timestamp, frame_id, metadata)`**
   - **Lines:** 67-98
   - **Purpose:** Add frame to circular buffer
   - **Thread-safe:** Uses `self._lock`

2. **`get_frames(count: int) -> List[BufferedFrame]`**
   - **Lines:** 100-110
   - **Purpose:** Get latest N frames

3. **`get_clip_frames(event_timestamp, pre_seconds, post_seconds) -> List[BufferedFrame]`**
   - **Lines:** 150-200
   - **Purpose:** Get frames around event timestamp
   - **Used by:** Event buffer for video clip generation

**Configuration Flow:**

- `frame_buffer_seconds` → `max_duration_seconds`
- `target_fps` → `target_fps` → Buffer size calculation
- Buffer size = `max_duration_seconds * target_fps`

**Data Structures:**

- `BufferedFrame` - Frame with metadata (frame, timestamp, frame_id, camera_id, metadata)
- `deque` - Circular buffer implementation

**Modification Points:**

- Line 67-98: Frame addition logic
- Line 150-200: Clip frame retrieval
- Buffer size calculation
- Frame metadata handling

---

### Event Buffer (`edge/buffering/event_buffer.py`)

**Purpose:** Manages event creation, snapshot capture, and video clip generation.

**Key Classes:**

#### `EventBuffer`

**Location:** `edge/buffering/event_buffer.py:192`

**Initialization:**
```python
EventBuffer(
    frame_buffer,
    video_encoder: Optional[VideoEncoder] = None,
    pre_event_seconds: float = 5.0,
    post_event_seconds: float = 5.0,
    max_pending_events: int = 100,
    enable_video_clips: bool = True
)
```

**Key Methods:**

1. **`create_event(camera_id, rule_id, severity, track_ids, bboxes, zone_id, details) -> Event`**
   - **Lines:** ~250-300
   - **Purpose:** Create event object
   - **Returns:** `Event` dataclass

2. **`_clip_generation_loop()`**
   - **Lines:** ~350-400
   - **Purpose:** Background thread for video clip generation
   - **Flow:** Processes events from queue, generates video clips

**Configuration Flow:**

- `pre_event_seconds` → `EventBuffer(pre_event_seconds=...)`
- `post_event_seconds` → `EventBuffer(post_event_seconds=...)`
- `enable_video_clips` → `EventBuffer(enable_video_clips=...)`
- `clip_output_dir` → `VideoEncoder(output_dir=...)`

**Data Structures:**

- `Event` - Event dataclass with metadata
- `EventClip` - Video clip associated with event
- `VideoEncoder` - Encodes frames to video file

**Modification Points:**

- Event creation logic
- Video clip generation
- Snapshot capture
- Event metadata

---

### Multi-Object Tracker (`edge/tracking/bytetrack.py`)

**Purpose:** Tracks objects across frames using ByteTrack algorithm.

**Key Classes:**

#### `MultiObjectTracker` / `ByteTracker`

**Location:** `edge/tracking/bytetrack.py:81`

**Initialization:**
```python
MultiObjectTracker(
    max_age: int = 30,
    min_hits: int = 3
)
```

**Key Methods:**

1. **`update(detections, frame) -> List[Dict]`**
   - **Lines:** ~200-350
   - **Purpose:** Update tracks with new detections
   - **Returns:** List of tracks with IDs, bboxes, classes
   - **Algorithm:**
     - Match high-confidence detections to existing tracks
     - Match low-confidence detections to lost tracks
     - Create new tracks for unmatched detections
     - Remove old lost tracks

**Configuration Flow:**

- `tracker_max_age` → `max_age` (frames to keep lost tracks)
- `tracker_min_hits` → `min_hits` (detections before track confirmed)

**Data Structures:**

- `STrack` - Single track representation
- `TrackState` - Track state enum (New, Tracked, Lost, Removed)

**Modification Points:**

- Tracking algorithm parameters
- Matching logic
- Track lifecycle management
- Prediction logic

---

### Rule Engine (`edge/rules/rule_engine.py`)

**Purpose:** Evaluates safety rules against detections and generates violations.

**Key Classes:**

#### `RuleEngine`

**Location:** `edge/rules/rule_engine.py:167`

**Initialization:**
```python
RuleEngine(
    zone_manager: ZoneManager,
    schedule_manager: ScheduleManager,
    proximity_detector: ProximityDetector,
    cooldown_manager: Optional[CooldownManager] = None,
    default_temporal_smoothing: bool = True
)
```

**Key Methods:**

1. **`evaluate(detections, frame_size, detected_ppe, smoke_fire_alerts) -> List[RuleViolation]`**
   - **Lines:** ~250-500
   - **Purpose:** Evaluate all rules against current frame
   - **Steps:**
     1. Get zones for each detection
     2. Check schedule (if rule has schedule_id)
     3. Evaluate each rule condition
     4. Apply temporal smoothing
     5. Check cooldown
     6. Generate violations
   - **Returns:** List of `RuleViolation` objects

2. **`add_rule(rule: Rule)`**
   - **Lines:** ~200-210
   - **Purpose:** Add rule to engine
   - **Flow:** Config → `Rule` object → `RuleEngine.add_rule()`

3. **`_evaluate_condition(condition, detections, detected_ppe, smoke_fire_alerts, zones)`**
   - **Lines:** ~400-600
   - **Purpose:** Evaluate single condition
   - **Handles:** PPE missing, proximity, zone entry, smoke/fire, etc.

**Configuration Flow:**

- Rules from config → `Rule` objects → `RuleEngine.add_rule()`
- Rule `cooldown_seconds` → `CooldownManager.set_rule_cooldown()`
- Rule `enabled` → Rule skipped if False
- Rule `zone_ids` → Rule only evaluated in specified zones

**Data Structures:**

- `Rule` - Rule definition with conditions
- `RuleCondition` - Single condition
- `RuleViolation` - Generated violation
- `TemporalSmoother` - Temporal smoothing for stability

**Modification Points:**

- Condition evaluation logic
- Temporal smoothing parameters
- Rule matching logic
- Add new condition types

---

### Cooldown Manager (`edge/rules/cooldown_manager.py`)

**Purpose:** Prevents alert spam by enforcing cooldown periods between alerts.

**Key Classes:**

#### `CooldownManager`

**Location:** `edge/rules/cooldown_manager.py:35`

**Initialization:**
```python
CooldownManager(
    default_cooldown_seconds: float = 300.0,
    cleanup_interval_seconds: float = 60.0,
    enable_auto_cleanup: bool = True
)
```

**Key Methods:**

1. **`check_and_start_cooldown(track_id, rule_id, cooldown_seconds) -> bool`**
   - **Lines:** 114-174
   - **Purpose:** Check if cooldown active, start new if not
   - **Returns:** `True` if alert allowed, `False` if in cooldown
   - **Thread-safe:** Uses `self._lock`

2. **`cleanup_expired()`**
   - **Lines:** ~200-220
   - **Purpose:** Remove expired cooldown entries
   - **Called by:** Background cleanup thread

**Configuration Flow:**

- Rule `cooldown_seconds` → `CooldownManager.set_rule_cooldown(rule_id, cooldown_seconds)`
- Default cooldown: 300 seconds (5 minutes)

**Data Structures:**

- `CooldownEntry` - Cooldown entry with start time and duration
- `_cooldowns: Dict[Tuple[int, str], CooldownEntry]` - Indexed by (track_id, rule_id)

**Modification Points:**

- Cooldown duration logic
- Cleanup frequency
- Cooldown key structure (currently track_id + rule_id)

---

### Zone Manager (`edge/rules/zone_rules.py`)

**Purpose:** Manages zone definitions and checks for zone violations.

**Key Classes:**

#### `ZoneManager`

**Location:** `edge/rules/zone_rules.py:54`

**Initialization:**
```python
ZoneManager(
    zones: Optional[List[Zone]] = None,
    coordinate_mode: str = 'normalized'
)
```

**Key Methods:**

1. **`get_zones_for_bbox(bbox, frame_size) -> List[Zone]`**
   - **Lines:** ~120-180
   - **Purpose:** Get all zones containing bbox center
   - **Used by:** Rule engine for zone-based rule evaluation

2. **`get_zones_for_point(point, frame_size) -> List[Zone]`**
   - **Lines:** 93-120
   - **Purpose:** Get zones containing a point
   - **Algorithm:** Point-in-polygon test

3. **`add_zone(zone: Zone)`**
   - **Lines:** 78-81
   - **Purpose:** Add zone to manager
   - **Flow:** Config → `Zone` object → `ZoneManager.add_zone()`

**Configuration Flow:**

- Zones from config → `Zone` objects → `ZoneManager.add_zone()`
- Zone `polygon` → Normalized coordinates [0-1] or pixels
- Zone `type` → Zone type enum
- Zone `ppe_required` → Zone-specific PPE requirements
- Zone `vehicles_allowed` → Allowed vehicle classes

**Data Structures:**

- `Zone` - Zone definition with polygon, type, requirements
- `ZoneViolation` - Zone violation event
- `ZoneType` - Zone type enum

**Modification Points:**

- Point-in-polygon algorithm
- Zone matching logic
- Zone coordinate conversion

---

### Store and Forward Queue (`edge/device_agent/connectivity.py`)

**Purpose:** Persistent queue for events during connectivity loss. Uses SQLite for durability.

**Key Classes:**

#### `StoreAndForwardQueue`

**Location:** `edge/device_agent/connectivity.py:33`

**Initialization:**
```python
StoreAndForwardQueue(
    db_path: str = '/tmp/event_queue.db',
    max_queue_size: int = 10000,
    max_retry_count: int = 5,
    retry_delay_seconds: float = 30.0
)
```

**Key Methods:**

1. **`enqueue(event_id, camera_id, rule_id, timestamp, severity, payload) -> bool`**
   - **Lines:** 127-200
   - **Purpose:** Add event to queue
   - **Steps:**
     1. Check queue size
     2. Insert into SQLite database
     3. Add to in-memory queue
   - **Thread-safe:** Uses `self._lock`

2. **`dequeue_batch(batch_size: int = 10) -> List[QueuedEvent]`**
   - **Lines:** ~250-280
   - **Purpose:** Get batch of events for upload

3. **`_upload_loop(interval: float)`**
   - **Lines:** 327-359
   - **Purpose:** Background upload worker thread
   - **Flow:**
     1. Dequeue batch of events
     2. Check retry delay
     3. Call upload handler
     4. Mark as uploaded or failed

**Configuration Flow:**

- `queue_db_path` → `StoreAndForwardQueue(db_path=...)`
- `max_queue_size` → `StoreAndForwardQueue(max_queue_size=...)`
- Upload handler set via `set_upload_handler()` → `_upload_event()` method

**Data Structures:**

- `QueuedEvent` - Event in queue with metadata
- SQLite database table: `events` with columns: id, camera_id, rule_id, timestamp, severity, payload, status, retry_count

**Modification Points:**

- Queue size management
- Retry logic
- Database schema
- Upload batch size

---

### Kafka Producer (`edge/device_agent/kafka_producer.py`)

**Purpose:** Publishes events to Kafka topic.

**Key Classes:**

#### `KafkaEventProducer`

**Initialization:**
```python
KafkaEventProducer(
    bootstrap_servers: str = 'localhost:9092',
    topic: str = 'safety-events',
    client_id: Optional[str] = None,
    enable_kafka: bool = True,
    acks: str = 'all',
    retries: int = 3
)
```

**Key Methods:**

1. **`publish_event(event: Dict, device_type: str = 'cpu') -> bool`**
   - **Lines:** 76-125
   - **Purpose:** Publish event to Kafka
   - **Returns:** `True` if successful
   - **Flow:**
     1. Add metadata to event
     2. Send to Kafka topic
     3. Wait for confirmation

**Configuration Flow:**

- `kafka.enabled` → Controls initialization
- `kafka.bootstrap_servers` → `KafkaEventProducer(bootstrap_servers=...)`
- `kafka.topic` → `KafkaEventProducer(topic=...)`
- `kafka.acks` → `KafkaEventProducer(acks=...)`
- `kafka.retries` → `KafkaEventProducer(retries=...)`
- `device.device_id` → `KafkaEventProducer(client_id=...)`

**Modification Points:**

- Kafka client configuration
- Event payload format
- Error handling
- Retry logic

---

## Complete Configuration Parameter Trace Table

| Config Parameter | Config File Location | Code Access Location | Component | Storage Location | Usage Location |
|-----------------|---------------------|---------------------|-----------|-----------------|----------------|
| `device.device_id` | `example_edge_config.yaml:6` | `main.py:323` | KafkaProducer | `kafka_producer.py` | Event metadata |
| `device.backend_url` | `example_edge_config.yaml:9` | `main.py:342,350,1250` | ConnectivityMonitor, _upload_event | - | HTTP upload endpoint |
| `kafka.enabled` | `example_edge_config.yaml:13` | `main.py:316` | KafkaProducer | - | Controls initialization |
| `kafka.bootstrap_servers` | `example_edge_config.yaml:14` | `main.py:321` | KafkaProducer | `kafka_producer.py:20` | Kafka connection |
| `kafka.topic` | `example_edge_config.yaml:15` | `main.py:322` | KafkaProducer | `kafka_producer.py:21` | Event publishing |
| `max_cameras` | `example_edge_config.yaml:20` | `main.py:194` | CameraManager | `camera_manager.py` | Camera limit |
| `target_fps` | `example_edge_config.yaml:21` | `main.py:173` | FrameBuffer | `frame_buffer.py:35` | Buffer size calculation |
| `frame_buffer_seconds` | `example_edge_config.yaml:22` | `main.py:172` | FrameBuffer | `frame_buffer.py:34` | Buffer duration |
| `pixels_per_meter` | `example_edge_config.yaml:23` | `main.py:256` | ProximityDetector | `proximity_rules.py` | Distance estimation |
| `enable_video_clips` | `example_edge_config.yaml:26` | `main.py:312` | EventBuffer | `event_buffer.py:221` | Video generation toggle |
| `pre_event_seconds` | `example_edge_config.yaml:27` | `main.py:310` | EventBuffer | `event_buffer.py:218` | Pre-event frame capture |
| `post_event_seconds` | `example_edge_config.yaml:28` | `main.py:311` | EventBuffer | `event_buffer.py:219` | Post-event frame capture |
| `clip_output_dir` | `example_edge_config.yaml:29` | `main.py:305` | VideoEncoder | `event_buffer.py:90` | Video file output |
| `queue_db_path` | `example_edge_config.yaml:32` | `main.py:338` | StoreAndForwardQueue | `connectivity.py:53` | SQLite database path |
| `max_queue_size` | `example_edge_config.yaml:33` | `main.py:339` | StoreAndForwardQueue | `connectivity.py:54` | Queue size limit |
| `alarms.enabled` | `example_edge_config.yaml:47` | `main.py:366` | AlarmScheduler | - | Controls initialization |
| `alarms.periodic_interval_seconds` | `example_edge_config.yaml:38` | `main.py:368` | AlarmScheduler | `alarm_scheduler.py:61` | Periodic alarm timing |
| `alarms.pre_event_seconds` | `example_edge_config.yaml:41` | `main.py:369` | AlarmScheduler | `alarm_scheduler.py:62` | Pre-event alarm timing |
| `alarms.post_event_seconds` | `example_edge_config.yaml:44` | `main.py:370` | AlarmScheduler | `alarm_scheduler.py:63` | Post-event alarm timing |
| `tracker_max_age` | `example_edge_config.yaml:50` | `main.py:246` | MultiObjectTracker | `bytetrack.py:89` | Track lifetime |
| `tracker_min_hits` | `example_edge_config.yaml:51` | `main.py:247` | MultiObjectTracker | `bytetrack.py:92` | Track confirmation |
| `detection.device` | `example_edge_config.yaml:55` | `main.py:216,225,231,238` | All detectors | Various | Model device placement |
| `detection.confidence_threshold` | `example_edge_config.yaml:56` | `main.py:221` | ObjectDetector | `object_detector.py:61` | Detection filtering |
| `detection.object_model` | `example_edge_config.yaml:59` | `main.py:220` | ObjectDetector | `object_detector.py:59` | Model path |
| `detection.ppe_model` | `example_edge_config.yaml:60` | `main.py:227` | PPEDetector | `ppe_detector.py:73` | Model path |
| `detection.smoke_fire_model` | `example_edge_config.yaml:61` | `main.py:240` | SmokeFireDetector | `smoke_fire_detector.py` | Model path |
| `detection.enable_ppe` | `example_edge_config.yaml:64` | `main.py:224` | PPEDetector | - | Controls initialization |
| `detection.enable_vehicle` | `example_edge_config.yaml:65` | `main.py:230` | VehicleDetector | - | Controls initialization |
| `detection.enable_smoke_fire` | `example_edge_config.yaml:66` | `main.py:236` | SmokeFireDetector | - | Controls initialization |
| `detection.vehicle_classes` | `example_edge_config.yaml:69-73` | `main.py:234` | VehicleDetector | `vehicle_detector.py` | Class filtering |
| `detection.default_ppe_required` | `example_edge_config.yaml:76-78` | `main.py:228` | PPEDetector | `ppe_detector.py:79` | Default PPE requirements |
| `detection.temporal_window` | `example_edge_config.yaml:81` | `main.py:241` | SmokeFireDetector | `smoke_fire_detector.py` | Temporal analysis |
| `cameras[].camera_id` | `example_edge_config.yaml:85` | `main.py:201` | CameraConfig | `camera_manager.py:30` | Camera identification |
| `cameras[].rtsp_url` | `example_edge_config.yaml:86` | `main.py:202` | CameraConfig | `camera_manager.py:31` | Stream URL |
| `cameras[].target_fps` | `example_edge_config.yaml:90` | `main.py:207` | CameraConfig | `camera_manager.py:37` | Frame rate control |
| `cameras[].ppe_required` | `example_edge_config.yaml:91-94` | `main.py:208` | CameraConfig | `camera_manager.py:46` | Camera-specific PPE |
| `rules.zones[].id` | `example_edge_config.yaml:115` | `main.py:264` | Zone | `zone_rules.py:28` | Zone identification |
| `rules.zones[].polygon` | `example_edge_config.yaml:117-121` | `main.py:266` | Zone | `zone_rules.py:30` | Zone boundaries |
| `rules.zones[].type` | `example_edge_config.yaml:122` | `main.py:267` | Zone | `zone_rules.py:31` | Zone type |
| `rules.zones[].ppe_required` | `example_edge_config.yaml:123-126` | `main.py:268` | Zone | `zone_rules.py:32` | Zone PPE requirements |
| `rules.rules[].id` | `example_edge_config.yaml:163` | `main.py:291` | Rule | `rule_engine.py:58` | Rule identification |
| `rules.rules[].conditions` | `example_edge_config.yaml:165-169` | `main.py:283-289` | RuleCondition | `rule_engine.py:44` | Rule conditions |
| `rules.rules[].severity` | `example_edge_config.yaml:170` | `main.py:294` | Rule | `rule_engine.py:61` | Violation severity |
| `rules.rules[].cooldown_seconds` | `example_edge_config.yaml:171` | `main.py:296` | Rule | `rule_engine.py:64` | Cooldown duration |

---

## Quick Reference: Code Modification Locations

### To Change Alarm Timing
- **File:** `edge/rules/alarm_scheduler.py`
- **Lines:** 200-250 (periodic loop), 250-300 (scheduled loop)
- **Config:** `alarms.periodic_interval_seconds`, `alarms.pre_event_seconds`, `alarms.post_event_seconds`

### To Change Detection Thresholds
- **File:** `edge/detectors/object_detector.py`
- **Lines:** 100-200 (detection filtering)
- **Config:** `detection.confidence_threshold`

### To Add New Rule Condition
- **File:** `edge/rules/rule_engine.py`
- **Lines:** 400-600 (`_evaluate_condition` method)
- **Add:** New `ConditionType` enum value, condition handler function

### To Modify Event Payload
- **File:** `edge/app/main.py`
- **Lines:** 882-890 (`_create_event`), 1175-1222 (`_send_alarm`)
- **Modify:** Event dictionary structure

### To Change Upload Logic
- **File:** `edge/app/main.py`
- **Lines:** 1224-1267 (`_upload_event`)
- **Add:** New upload channels, modify retry logic

### To Modify Frame Processing
- **File:** `edge/app/main.py`
- **Lines:** 458-695 (`_process_frame`)
- **Add/Remove:** Processing steps, change order

---

## End of Documentation

This comprehensive guide covers:
- ✅ All configuration parameters and their data flow
- ✅ Every module with detailed code locations
- ✅ Data flow diagrams
- ✅ Modification guides
- ✅ Complete parameter trace table

Use this document as your reference when modifying any part of the Safety Compliance System.

---

## Data Flow Diagrams

### Complete Frame Processing Flow

```
Camera Stream
    ↓
CameraManager._capture_loop()
    ↓
CameraStream.get_frame()
    ↓
_on_frame(camera_id, frame, timestamp)
    ↓
FrameBuffer.add_frame(camera_id, frame, timestamp)
    ↓
ThreadPoolExecutor.submit(_process_frame, ...)
    ↓
_process_frame(camera_id, frame, timestamp)
    ├─→ ObjectDetector.detect(frame)
    │   └─→ Detections: [{bbox, class, confidence}, ...]
    ├─→ MultiObjectTracker.update(detections, frame)
    │   └─→ Tracks: [{id, bbox, class, age, hits}, ...]
    ├─→ VehicleDetector.detect_from_object_detections(detections)
    │   └─→ Vehicles: [{bbox, class, track_id}, ...]
    ├─→ Filter persons from detections
    │   └─→ Persons: [{bbox, track_id}, ...]
    ├─→ PPEDetector.check_compliance(frame, person_bbox, zone_ids, track_id)
    │   └─→ PPE Status: {compliant, detected_ppe, violations}
    ├─→ SmokeFireDetector.detect(frame)
    │   └─→ Smoke/Fire Alerts: [{type, severity, bbox}, ...]
    ├─→ RuleEngine.evaluate(detections, detected_ppe, smoke_fire_alerts)
    │   ├─→ ZoneManager.get_zones_for_bbox(bbox, frame_size)
    │   ├─→ ProximityDetector.check_proximity(persons, vehicles)
    │   ├─→ CooldownManager.check_and_start_cooldown(track_id, rule_id)
    │   └─→ RuleViolation objects
    ├─→ AlarmScheduler.register_violation(...) (for each violation)
    │   └─→ Starts periodic alarm tracking
    └─→ _create_event(camera_id, violation, ...) (for each violation)
        ├─→ EventBuffer.create_event(...)
        ├─→ UploadQueue.enqueue(...)
        ├─→ AlarmScheduler.schedule_pre_event_alarm(...)
        ├─→ AlarmScheduler.schedule_post_event_alarm(...)
        └─→ Schedule video generation
```

### Alarm Flow

```
Rule Violation Detected
    ↓
AlarmScheduler.register_violation(...)
    ├─→ Immediate alarm sent (alarm_callback)
    └─→ Added to _active_violations
        ↓
    Periodic Alarm Loop (every 4s by default)
        ├─→ Check time_since_last_alarm >= periodic_interval_seconds
        └─→ Send periodic alarm (alarm_callback)
            ↓
        _send_alarm(...)
            ├─→ Create alarm event payload
            └─→ UploadQueue.enqueue(...)

Event Created
    ↓
AlarmScheduler.schedule_pre_event_alarm(event_timestamp, ...)
    └─→ Calculate: alarm_time = event_timestamp - pre_event_seconds
        └─→ Add to _scheduled_alarms
            ↓
    Scheduled Alarm Loop (checks every 50ms)
        ├─→ Check if current_time >= alarm_time
        └─→ Send pre-event alarm
            ↓
        _send_alarm(..., alarm_type='pre_event')

AlarmScheduler.schedule_post_event_alarm(event_timestamp, ...)
    └─→ Calculate: alarm_time = event_timestamp + post_event_seconds
        └─→ Add to _scheduled_alarms
            ↓
    Scheduled Alarm Loop
        ├─→ Check if current_time >= alarm_time
        └─→ Send post-event alarm
            ↓
        _send_alarm(..., alarm_type='post_event')
```

### Event Upload Flow

```
Event Created
    ↓
UploadQueue.enqueue(event_id, camera_id, rule_id, timestamp, severity, payload)
    ├─→ Check queue size < max_queue_size
    ├─→ Insert into SQLite database
    └─→ Add to in-memory queue
        ↓
    Upload Worker Thread (runs every 5s by default)
        ├─→ Dequeue batch of events
        ├─→ Check retry delay
        └─→ Call upload_handler(event)
            ↓
        _upload_event(event)
            ├─→ Try Kafka (if enabled)
            │   └─→ KafkaEventProducer.publish_event(event.payload)
            └─→ Fallback to HTTP
                └─→ POST {backend_url}/api/events
                    ├─→ Success: mark_uploaded(event_id)
                    └─→ Failure: mark_failed(event_id), retry later
```

---

## Configuration Parameter Flow Map

### Complete Parameter Trace

For each configuration parameter, trace from config file → code usage:

**Example: `alarms.periodic_interval_seconds`**

1. **Config File:** `configs/edge/example_edge_config.yaml:38`
   ```yaml
   alarms:
     periodic_interval_seconds: 4.0
   ```

2. **Config Loading:** `edge/app/main.py:138`
   ```python
   self.config = yaml.safe_load(f)  # Loads entire config
   ```

3. **Config Access:** `edge/app/main.py:365-370`
   ```python
   alarm_config = self.config.get('alarms', {})
   periodic_interval_seconds = alarm_config.get('periodic_interval_seconds', 4.0)
   ```

4. **Component Initialization:** `edge/app/main.py:367-371`
   ```python
   self.alarm_scheduler = AlarmScheduler(
       periodic_interval_seconds=alarm_config.get('periodic_interval_seconds', 4.0),
       ...
   )
   ```

5. **Storage:** `edge/rules/alarm_scheduler.py:61`
   ```python
   self.periodic_interval_seconds = periodic_interval_seconds
   ```

6. **Usage:** `edge/rules/alarm_scheduler.py:200-220`
   ```python
   def _periodic_alarm_loop(self):
       while not self._stop_event.is_set():
           for violation in self._active_violations.values():
               time_since_last = current_time - violation.last_alarm_time
               if time_since_last >= self.periodic_interval_seconds:  # <-- USED HERE
                   # Send alarm
   ```

**All parameters follow similar pattern:**
- Config file → `_load_config()` → `self.config` dictionary
- `self.config.get('section', {}).get('key', default)` → Component initialization
- Component stores parameter → Used in component logic

---

## Modification Guide

### How to Modify Each Component

#### 1. Change Alarm Timing

**File:** `edge/rules/alarm_scheduler.py`

**Modify periodic interval:**
- Line 200-220: `_periodic_alarm_loop()` - Change check interval or timing logic
- Line 61: `self.periodic_interval_seconds` - Change default or add validation

**Modify pre/post-event timing:**
- Line 152-170: `schedule_pre_event_alarm()` - Change alarm time calculation
- Line 172-190: `schedule_post_event_alarm()` - Change alarm time calculation

#### 2. Change Detection Thresholds

**File:** `edge/detectors/object_detector.py`

**Modify confidence threshold:**
- Line 100-150: `detect()` method - Filter detections by confidence
- Line 43-58: `__init__()` - Change default threshold

#### 3. Change Rule Evaluation Logic

**File:** `edge/rules/rule_engine.py`

**Modify condition checking:**
- Line 200-400: `evaluate()` method - Change rule evaluation logic
- Line 100-200: Condition handlers - Modify condition checking

#### 4. Change Event Creation

**File:** `edge/app/main.py`

**Modify event payload:**
- Line 882-890: `_create_event()` - Change event structure
- Line 1175-1222: `_send_alarm()` - Change alarm payload

#### 5. Change Upload Logic

**File:** `edge/app/main.py`

**Modify upload handler:**
- Line 1224-1267: `_upload_event()` - Change Kafka/HTTP upload logic
- Add custom upload channels

#### 6. Change Frame Processing

**File:** `edge/app/main.py`

**Modify processing pipeline:**
- Line 458-695: `_process_frame()` - Add/remove/modify processing steps
- Change detection order
- Add custom filters

---

## Code Modification Reference

### Key Files and Their Purposes

| File | Purpose | Key Modification Points |
|------|---------|------------------------|
| `edge/app/main.py` | Main orchestrator | Frame processing, event creation, component initialization |
| `edge/rules/alarm_scheduler.py` | Alarm management | Alarm timing, violation tracking, alarm sending |
| `edge/rules/rule_engine.py` | Rule evaluation | Condition checking, violation generation |
| `edge/detectors/object_detector.py` | Object detection | Detection logic, model loading, post-processing |
| `edge/buffering/frame_buffer.py` | Frame storage | Buffer management, frame retrieval |
| `edge/device_agent/connectivity.py` | Event upload | Queue management, upload retry logic |
| `edge/app/camera_manager.py` | Camera management | Stream handling, reconnection logic |

### Common Modification Patterns

1. **Add New Configuration Parameter:**
   - Add to `configs/edge/example_edge_config.yaml`
   - Access in `edge/app/main.py:initialize()` via `self.config.get()`
   - Pass to component initialization
   - Use in component logic

2. **Add New Detection Step:**
   - Create detector class in `edge/detectors/`
   - Initialize in `edge/app/main.py:initialize()`
   - Add detection call in `_process_frame()`
   - Pass results to rule engine

3. **Add New Rule Condition:**
   - Add condition type to `ConditionType` enum in `rule_engine.py`
   - Add condition handler in `RuleEngine.evaluate()`
   - Add condition to config file

4. **Modify Alarm Behavior:**
   - Edit `AlarmScheduler` methods
   - Change timing logic in alarm loops
   - Modify alarm payload in `_send_alarm()`

---

## Summary

This documentation provides:
- Complete configuration parameter mapping
- Detailed module documentation with code locations
- Data flow diagrams
- Modification guides for each component

Use this as a reference when modifying any part of the system. Each parameter and module is documented with:
- Where it's defined (config file)
- Where it's used (code file and line numbers)
- How data flows through the system
- How to modify it

For specific implementation details, refer to the actual source code files mentioned in each section.

