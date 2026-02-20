# Usage Guide - Safety Compliance System

Complete guide for using the Safety Compliance System.

## Table of Contents

1. [Quick Start](#quick-start)
2. [System Entry Points](#system-entry-points)
3. [Configuration](#configuration)
4. [Running the System](#running-the-system)
5. [MongoDB Options](#mongodb-options)
6. [Model Requirements](#model-requirements)
7. [Camera Configuration](#camera-configuration)
8. [Troubleshooting](#troubleshooting)

---

## Quick Start

### Prerequisites

1. **Activate the conda environment:**
```bash
conda activate safety_system
```

2. **Verify installation:**
```bash
./scripts/check_system.sh
```

3. **Expected status:**
- ✅ Python 3.10+
- ✅ PyTorch with CUDA
- ✅ All packages installed
- ⚠️ MongoDB (optional for testing)
- ⚠️ Models (download when ready)

---

## System Entry Points

The system can be started in **two ways**:

### Method 1: Shell Script (Recommended)

```bash
./scripts/start_system.sh [OPTIONS]
```

**Options:**
- `--config PATH` - Configuration file path (default: `configs/system_config.yaml`)
- `--mode MODE` - Deployment mode: edge|cloud|hybrid (default: edge)
- `--cameras NUM` - Number of cameras (default: 4)
- `--help` - Show help message

**Example:**
```bash
./scripts/start_system.sh --config configs/system_config.yaml --mode edge
```

### Method 2: Python Module (Direct)

```bash
python -m safety_system.main [OPTIONS]
```

**Options:**
- `--config CONFIG` - Configuration file path
- `--cameras CAMERAS` - Number of cameras to monitor
- `--mode {edge,cloud,hybrid}` - Deployment mode
- `--debug` - Enable debug logging

**Examples:**
```bash
# Show help
python -m safety_system.main --help

# Start with default config
python -m safety_system.main

# Start with custom config and debug mode
python -m safety_system.main --config configs/system_config.yaml --debug

# Start without MongoDB (see config section below)
python -m safety_system.main --config configs/test_config.yaml
```

---

## Configuration

### Main Configuration File

Location: `configs/system_config.yaml`

**Key sections:**

#### 1. Device Settings
```yaml
device: 'cuda'  # cuda, cpu
deployment_mode: 'edge'  # edge, cloud, hybrid
```

#### 2. Model Paths
```yaml
models:
  object_detector: 'models/checkpoints/yolov8n.pt'
  ppe_detector: 'models/checkpoints/ppe_detector.pt'
  smoke_fire_detector: 'models/checkpoints/smoke_fire_detector.pt'
  action_recognizer: 'models/checkpoints/action_recognizer.pt'
```

#### 3. Database Configuration
```yaml
database:
  enabled: true  # Set to false to run without MongoDB
  host: 'localhost'
  port: 27017
  db_name: 'safety_compliance'
```

#### 4. Alert Configuration
```yaml
alerts:
  enabled: true
  video_clip_duration: 3  # seconds
  severity_levels:
    - low
    - medium
    - high
    - critical
```

#### 5. Alarm Scheduler Configuration (Edge Config)
```yaml
alarms:
  # Send periodic alarms every N seconds while a person is in violation
  periodic_interval_seconds: 4.0
  
  # Send alarm N seconds before an event occurs
  pre_event_seconds: 0.5
  
  # Send alarm N seconds after an event occurs
  post_event_seconds: 0.5
  
  # Enable alarm scheduling
  enabled: true
```

**Alarm Features:**
- **Periodic Alarms**: Continuously sends alarms every 4 seconds (configurable) while a violation is active
- **Pre-Event Alarms**: Sends alarm 500ms (configurable) before an event occurs
- **Post-Event Alarms**: Sends alarm 500ms (configurable) after an event occurs
- All alarms are queued through the same upload system as regular events

### Running Without MongoDB

**Option 1: Edit main config**
```bash
nano configs/system_config.yaml

# Change:
database:
  enabled: false  # Set this to false
```

**Option 2: Create test config**
```bash
cp configs/system_config.yaml configs/test_config.yaml
nano configs/test_config.yaml

# Set database.enabled: false
# Then run:
python -m safety_system.main --config configs/test_config.yaml
```

See: [START_WITHOUT_MONGODB.md](START_WITHOUT_MONGODB.md) for details.

---

## Running the System

### Scenario 1: Testing/Development (No MongoDB, No Models)

```bash
# 1. Edit config to disable database
nano configs/system_config.yaml
# Set: database.enabled: false

# 2. Create test config without models
cat > configs/test_config.yaml << EOF
device: 'cpu'
deployment_mode: 'edge'
database:
  enabled: false
alerts:
  enabled: false
EOF

# 3. Start system
python -m safety_system.main --config configs/test_config.yaml --debug
```

**Expected result:**
```
Safety Compliance System Starting
Configuration: configs/test_config.yaml
No cameras configured in the system
System initialized but not monitoring any cameras
```

This is **normal** - you need to add cameras to the configuration.

### Scenario 2: Production (With MongoDB and Models)

```bash
# 1. Install MongoDB (if not done)
./scripts/install_mongodb.sh

# 2. Download models
python scripts/download_models.py

# 3. Configure cameras (see Camera Configuration below)
nano configs/system_config.yaml

# 4. Start system
./scripts/start_system.sh
```

### Scenario 3: Single Camera Test

```bash
# 1. Configure one camera in system_config.yaml:
cameras:
  max_cameras: 1

# 2. Add camera configuration in Python:
python << EOF
from safety_system.core.system import SafetyComplianceSystem

# Initialize system
system = SafetyComplianceSystem('configs/system_config.yaml')

# Add camera
camera_config = {
    'rtsp_url': 'rtsp://your-camera-ip:554/stream',
    'location': 'Main Entrance',
    'ppe_required': ['hardhat', 'vest'],
    'enable_smoke_fire': True
}
system.add_camera('camera1', camera_config)

# Start monitoring
import asyncio
asyncio.run(system.start_monitoring())
EOF
```

---

## MongoDB Options

### Option 1: System Installation (Production)

```bash
# Ubuntu/Debian
./scripts/install_mongodb.sh

# Verify
python -c "from pymongo import MongoClient; MongoClient(); print('✅ Connected')"
```

### Option 2: Docker (Development)

```bash
# Start MongoDB in Docker
./scripts/start_mongodb_docker.sh

# Check status
docker ps | grep mongo
```

**Note:** Docker MongoDB may have permission issues. Use system installation for production.

### Option 3: MongoDB Atlas (Cloud)

1. Sign up at https://www.mongodb.com/cloud/atlas
2. Create cluster and get connection string
3. Update `configs/system_config.yaml`:
```yaml
database:
  host: 'mongodb+srv://username:password@cluster.mongodb.net'
  port: 27017
  db_name: 'safety_compliance'
```

### Option 4: Run Without MongoDB

See [START_WITHOUT_MONGODB.md](START_WITHOUT_MONGODB.md)

```yaml
database:
  enabled: false

alerts:
  storage_type: 'file'  # Store alerts in files
  storage_path: 'alerts/'
```

---

## Model Requirements

### Required Models

1. **Object Detector** - `yolov8n.pt` (6MB)
2. **PPE Detector** - `ppe_detector.pt` (custom trained)
3. **Smoke/Fire Detector** - `smoke_fire_detector.pt` (custom trained)
4. **Action Recognizer** - `action_recognizer.pt` (custom trained)

### Downloading Models

```bash
# Download base YOLO model
python scripts/download_models.py

# Custom models (PPE, Smoke/Fire, Action) need to be:
# 1. Trained separately on your data
# 2. Placed in models/checkpoints/
# 3. Referenced in configs/system_config.yaml
```

### Using Pre-trained YOLO Only

For testing with just object detection:

```yaml
# configs/test_config.yaml
models:
  object_detector: 'models/checkpoints/yolov8n.pt'
  # Comment out or set to null:
  # ppe_detector: null
  # smoke_fire_detector: null
  # action_recognizer: null

# Disable features that need custom models
ppe:
  enabled: false
smoke_fire:
  enabled: false
actions:
  enabled: false
```

---

## Camera Configuration

### RTSP Camera Setup

**1. Add to `configs/system_config.yaml`:**
```yaml
# Example camera configurations would go in application code
# The system supports adding cameras programmatically
```

**2. Add cameras programmatically:**
```python
from safety_system.core.system import SafetyComplianceSystem

system = SafetyComplianceSystem('configs/system_config.yaml')

# Camera 1: Main entrance
system.add_camera('main_entrance', {
    'rtsp_url': 'rtsp://192.168.1.100:554/stream1',
    'location': 'Main Entrance',
    'ppe_required': ['hardhat', 'vest', 'safety_glasses'],
    'enable_smoke_fire': True,
    'enable_action_recognition': True
})

# Camera 2: Warehouse
system.add_camera('warehouse', {
    'rtsp_url': 'rtsp://192.168.1.101:554/stream1',
    'location': 'Warehouse Floor',
    'ppe_required': ['hardhat', 'vest'],
    'enable_smoke_fire': True,
    'enable_action_recognition': False
})
```

### Testing with Video File

```python
# Use video file instead of RTSP
system.add_camera('test_camera', {
    'rtsp_url': 'file:///path/to/video.mp4',  # Local video file
    'location': 'Test Area',
    'ppe_required': ['hardhat'],
    'enable_smoke_fire': False
})
```

### Testing with Webcam

```python
# Use webcam (device 0)
system.add_camera('webcam', {
    'rtsp_url': '0',  # Webcam device ID
    'location': 'Development Test',
    'ppe_required': [],
    'enable_smoke_fire': False
})
```

---

## Troubleshooting

### Issue 1: "No module named safety_system.main"

**Solution:**
```bash
conda activate safety_system
pip install -e .
```

### Issue 2: "No cameras configured"

**Expected:** This is normal on first run. You need to add cameras.

**Solution:**
- Add cameras programmatically (see Camera Configuration above)
- Or create camera configurations in your application code

### Issue 3: "MongoDB is not running"

**Solutions:**
1. **Start MongoDB:** `sudo systemctl start mongod`
2. **Install MongoDB:** `./scripts/install_mongodb.sh`
3. **Run without MongoDB:** Set `database.enabled: false` in config

See: [MONGODB_SETUP.md](MONGODB_SETUP.md)

### Issue 4: "Missing model files"

**Solution:**
```bash
# Download base models
python scripts/download_models.py

# For custom models (PPE, smoke/fire), you need to:
# 1. Train them on your dataset
# 2. Place in models/checkpoints/
# 3. Update paths in configs/system_config.yaml
```

### Issue 5: CUDA out of memory

**Solutions:**
1. **Use CPU mode:**
```yaml
device: 'cpu'
```

2. **Reduce batch size:**
```yaml
performance:
  batch_size: 1
```

3. **Reduce number of cameras**

### Issue 6: Low FPS / Performance

**Solutions:**
1. **Enable TensorRT** (if available):
```yaml
performance:
  enable_tensorrt: true
```

2. **Lower resolution:**
```yaml
streaming:
  target_width: 640
  target_height: 480
```

3. **Use smaller model:**
```yaml
models:
  object_detector: 'models/checkpoints/yolov8n.pt'  # Nano (fastest)
  # Instead of yolov8s.pt (small) or yolov8m.pt (medium)
```

---

## Command Reference

### Essential Commands

```bash
# Activate environment
conda activate safety_system

# System health check
./scripts/check_system.sh

# Download models
python scripts/download_models.py

# Start system (shell script)
./scripts/start_system.sh

# Start system (Python)
python -m safety_system.main

# Run tests
pytest tests/ -v

# Check GPU
python -c "import torch; print('CUDA:', torch.cuda.is_available())"
```

### Debugging Commands

```bash
# Start with debug logging
python -m safety_system.main --debug

# Check imports
python -c "from safety_system.core import system; print('✅ OK')"

# Check MongoDB
python -c "from pymongo import MongoClient; MongoClient(); print('✅ OK')"

# View logs
tail -f logs/system_*.log

# Check running processes
ps aux | grep python
```

---

## Next Steps

1. **Testing:** See [TESTING_GUIDE.md](TESTING_GUIDE.md)
2. **MongoDB Setup:** See [MONGODB_SETUP.md](MONGODB_SETUP.md)
3. **Quick Start:** See [QUICKSTART.md](QUICKSTART.md)
4. **Architecture:** See [CLAUDE.md](CLAUDE.md)
5. **Issues:** See [KNOWN_ISSUES.md](KNOWN_ISSUES.md)

---

## Summary

**The system is ready to run!**

- ✅ Entry point created: `safety_system.main`
- ✅ Two start methods available (shell script + Python)
- ✅ Can run with or without MongoDB
- ✅ Can run with or without models (for testing)
- ✅ Comprehensive error handling
- ✅ Debug mode available

**Start here:** `python -m safety_system.main --help`

**Happy monitoring!** 🚀
