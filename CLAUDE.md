# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is an **industrial safety compliance monitoring system** using computer vision for multi-camera safety compliance. The system detects PPE violations, smoke/fire hazards, vehicle-human proximity, and unsafe behaviors in real-time across 4-16+ cameras with edge and cloud deployment options.

## Repository Structure (Mono-repo Architecture)

```
safety_compliance_system/
├── edge/                           # Edge node software
│   ├── app/                        # Main edge application
│   │   ├── main.py                 # Entry point
│   │   └── camera_manager.py       # Hot add/remove cameras
│   ├── detectors/                  # Detection modules
│   │   ├── object_detector.py      # Person + object detection
│   │   ├── ppe_detector.py         # PPE compliance
│   │   ├── vehicle_detector.py     # Industrial vehicles
│   │   └── smoke_fire_detector.py  # Temporal fire/smoke
│   ├── tracking/                   # Object tracking
│   │   └── bytetrack.py            # ByteTrack implementation
│   ├── rules/                      # Rule engine
│   │   ├── rule_engine.py          # Core rule evaluation
│   │   ├── zone_rules.py           # Zone management
│   │   ├── schedule_rules.py       # Time-based rules
│   │   ├── proximity_rules.py      # Vehicle-human distance
│   │   └── cooldown_manager.py     # Track ID cooldowns
│   ├── buffering/                  # Frame/event buffering
│   │   ├── frame_buffer.py         # Circular frame buffer
│   │   └── event_buffer.py         # Pre/post clip storage
│   ├── calibration/                # Camera calibration
│   │   └── homography.py           # Ground plane calibration
│   └── device_agent/               # Device management
│       └── connectivity.py         # Store-and-forward queue
├── backend/                        # FastAPI control plane
│   └── services/
│       ├── event_service/          # Event ingestion
│       └── device_service/         # Device registry
├── frontend/                       # React control plane UI (placeholder)
├── ml/                             # ML training & export (placeholder)
├── infra/                          # Infrastructure as code (placeholder)
├── configs/                        # Configuration files
│   ├── edge/                       # Edge configurations
│   ├── zones/                      # Zone definitions
│   └── schedules/                  # Schedule definitions
├── src/safety_system/              # Legacy code (being migrated)
├── models/                         # Model checkpoints
├── scripts/                        # Utility scripts
└── docs/                           # Documentation
```

## Development Commands

### Quick Start Setup
```bash
# Automated setup (recommended)
./setup.sh

# This script will:
# - Create conda environment from environment.yml
# - Install package in development mode
# - Create necessary directories
# - Check CUDA, MongoDB, FFmpeg availability
```

### Manual Environment Setup
```bash
# Option 1: Full environment (pinned versions)
conda env create -f environment.yml
conda activate safety_system

# Option 2: Simplified environment (if Option 1 fails)
conda env create -f environment_simple.yml
conda activate safety_system

# Option 3: CPU-only (no CUDA)
pip install -r requirements_cpu.txt

# Install package in development mode
pip install -e .
```

### Running the Edge Application

**Entry Point:** `edge/app/main.py`

```bash
# Start edge application
python -m edge.app.main --config configs/edge/example_edge_config.yaml

# With debug logging
python -m edge.app.main --config configs/edge/example_edge_config.yaml --debug
```

### Running the Backend Services

```bash
# Start event service
cd backend/services/event_service
uvicorn main:app --host 0.0.0.0 --port 8001

# Start device service
cd backend/services/device_service
uvicorn main:app --host 0.0.0.0 --port 8002
```

### Testing
```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=edge --cov-report=html
```

## Architecture Overview

### Edge Application Architecture

```
SafetyComplianceEdge (orchestrator)
  ├─ CameraManager (hot add/remove cameras)
  │   └─ CameraStream (per camera)
  │       └─ RTSP frame capture
  ├─ FrameBuffer (circular buffer for video clips)
  ├─ Detection Pipeline
  │   ├─ ObjectDetector (YOLOv8 - person/object detection)
  │   ├─ MultiObjectTracker (ByteTrack - identity tracking)
  │   ├─ PPEDetector (zone-aware PPE compliance)
  │   ├─ VehicleDetector (forklift, truck, loader, crane)
  │   └─ SmokeFireDetector (temporal fire/smoke)
  ├─ RuleEngine
  │   ├─ ZoneManager (polygon ROIs, per-zone PPE)
  │   ├─ ScheduleManager (time-based enforcement)
  │   ├─ ProximityDetector (vehicle-human distance)
  │   └─ CooldownManager (alert throttling)
  ├─ EventBuffer (snapshot + video clip generation)
  └─ StoreAndForwardQueue (SQLite persistence)
```

### Key Design Patterns

1. **Pipeline Pattern**: Camera → Detection → Tracking → Rules → Events
2. **Temporal Smoothing**: Multi-frame analysis to reduce false positives
3. **Zone-based Rules**: Per-zone PPE requirements and vehicle access
4. **Store-and-Forward**: SQLite queue for connectivity resilience
5. **Cooldown Management**: Track ID + Rule ID based alert throttling

## Core Components

### Detectors (`edge/detectors/`)

- **ObjectDetector** - YOLOv8/ONNX for person and object detection
- **PPEDetector** - Zone-aware PPE compliance (12 PPE types)
- **VehicleDetector** - Industrial vehicles (forklift, truck, loader, crane, pallet_jack)
- **SmokeFireDetector** - Multi-frame temporal analysis with severity levels

### Rule Engine (`edge/rules/`)

- **RuleEngine** - Combines zone, schedule, and proximity rules
- **ZoneManager** - Polygon ROIs with per-zone PPE requirements
- **ScheduleManager** - Time-based enforcement with shifts
- **ProximityDetector** - Vehicle-human distance measurement
- **CooldownManager** - Prevents alert spam with configurable cooldowns

### Calibration (`edge/calibration/`)

- **GroundPlaneCalibrator** - Homography-based image-to-world transformation
- **DistanceEstimator** - Pixel-to-meter distance calculation

### Buffering (`edge/buffering/`)

- **CircularFrameBuffer** - Stores recent frames for video clips
- **EventBuffer** - Captures pre/post event frames and encodes video

### Device Agent (`edge/device_agent/`)

- **StoreAndForwardQueue** - SQLite-backed event queue for offline operation
- **ConnectivityMonitor** - Backend connectivity monitoring

## Configuration

### Edge Configuration (`configs/edge/example_edge_config.yaml`)

```yaml
device:
  device_id: "edge_node_001"
  backend_url: "http://localhost:8001"

detection:
  device: "cpu"  # or "cuda"
  confidence_threshold: 0.5
  enable_ppe: true
  enable_vehicle: true
  enable_smoke_fire: true

cameras:
  - camera_id: "cam_001"
    rtsp_url: "rtsp://192.168.1.100:554/stream"
    ppe_required: [hardhat, vest]
    zones: [loading_zone_a]

rules:
  zones:
    - id: "loading_zone_a"
      polygon: [[0.1, 0.2], [0.5, 0.2], [0.5, 0.8], [0.1, 0.8]]
      ppe_required: [hardhat, vest, boots]
      vehicles_allowed: [forklift, pallet_jack]

  rules:
    - id: "ppe_hardhat"
      conditions:
        - type: "ppe_missing"
          parameters: {items: [hardhat]}
      severity: "high"
      cooldown_seconds: 300
```

## API Endpoints (Backend)

### Event Service (port 8001)
- `POST /api/events` - Create event
- `GET /api/events` - List events with filters
- `GET /api/events/{id}` - Get event details
- `PATCH /api/events/{id}/status` - Update event status
- `POST /api/events/{id}/snapshot` - Upload snapshot
- `POST /api/events/{id}/video` - Upload video clip

### Device Service (port 8002)
- `POST /api/devices/register` - Register device
- `POST /api/devices/{id}/heartbeat` - Device heartbeat
- `GET /api/devices/{id}/config` - Get device config
- `PUT /api/devices/{id}/config` - Update device config

## Detection Capabilities

### PPE Detection (12 types)
- Head: hardhat, safety_glasses, goggles, face_shield, mask, respirator, ear_protection
- Body: vest, coveralls, harness
- Hands: gloves
- Feet: boots

### Vehicle Detection
- forklift (3m proximity threshold)
- truck (5m proximity threshold)
- loader (4m proximity threshold)
- crane (8m proximity threshold)
- pallet_jack (2m proximity threshold)

### Smoke/Fire Detection
- Temporal analysis (10-frame window)
- Severity levels: critical, high, medium, low
- Color-based fallback for development

## Rule Types

### Condition Types
- `ppe_missing` - Missing required PPE items
- `proximity` - Vehicle-human distance violation
- `zone_entry` - Unauthorized zone entry
- `vehicle_in_zone` - Vehicle in restricted zone
- `action_detected` - Unsafe action detected
- `smoke_fire` - Smoke/fire detection

### Severity Levels
- `critical` - Immediate action required
- `high` - High priority alert
- `medium` - Standard violation
- `low` - Minor issue
- `info` - Informational only

## Event Lifecycle

1. **new** - Event created, pending review
2. **acknowledged** - Reviewed by operator
3. **resolved** - Action taken
4. **dismissed** - Not actionable
5. **false_alarm** - Incorrect detection

## Performance Targets

| Platform | Cameras | FPS/Camera | Latency |
|----------|---------|------------|---------|
| CPU (i7/Ryzen) | 4 | 10-15 | <500ms |
| Jetson Xavier | 4 | 15-20 | <200ms |
| RTX 4080 | 8-12 | 25-30 | <100ms |

## Common Development Tasks

### Adding a New Rule

```python
from edge.rules.rule_engine import Rule, RuleCondition, ConditionType, RuleSeverity

rule = Rule(
    id="custom_rule",
    name="Custom Safety Rule",
    conditions=[
        RuleCondition(
            type=ConditionType.PPE_MISSING,
            parameters={'items': ['hardhat', 'vest']}
        )
    ],
    severity=RuleSeverity.HIGH,
    zone_ids=['zone_a'],
    cooldown_seconds=300
)
rule_engine.add_rule(rule)
```

### Adding a New Zone

```python
from edge.rules.zone_rules import Zone, ZoneType

zone = Zone(
    id="new_zone",
    name="New Restricted Zone",
    polygon=[(0.1, 0.1), (0.5, 0.1), (0.5, 0.5), (0.1, 0.5)],
    zone_type=ZoneType.RESTRICTED,
    ppe_required=['hardhat', 'vest'],
    vehicles_allowed=['forklift']
)
zone_manager.add_zone(zone)
```

### Adding a New Camera

```python
from edge.app.camera_manager import CameraConfig

config = CameraConfig(
    camera_id="cam_new",
    rtsp_url="rtsp://192.168.1.105:554/stream",
    name="New Camera",
    ppe_required=['hardhat', 'vest'],
    zones_enabled=['zone_a']
)
camera_manager.add_camera(config)
```

## Dependencies

### Core Dependencies
- **PyTorch 2.0+** - Deep learning framework
- **Ultralytics** - YOLO models
- **OpenCV** - Computer vision
- **FastAPI** - Backend services
- **SQLite** - Store-and-forward queue
- **PyMongo** - MongoDB client (optional)

### Tracking Dependencies
- **filterpy** - Kalman filtering
- **lap** - Linear assignment problem solver

## File Locations

### Configuration
- `configs/edge/` - Edge configurations
- `configs/zones/` - Zone definitions
- `configs/schedules/` - Schedule definitions

### Models
- `models/` - Model checkpoints (.pt, .onnx)

### Logs
- `logs/` - Application logs

### Temporary
- `/tmp/event_clips/` - Video clips
- `/tmp/event_queue.db` - SQLite queue

## Code Style

- Follow PEP 8 conventions
- Use type hints for function signatures
- Docstrings in Google style format
- Logging: Use module-level logger
- Error handling: Catch specific exceptions, provide fallbacks

## Legacy Code

The `src/safety_system/` directory contains legacy code being migrated to the new mono-repo structure. New development should use the `edge/` module.
