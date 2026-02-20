# Test Pipeline Without GUI

This script tests the pipeline directly without the Gradio GUI, processes one camera feed, and reads generated alarms from the database.

## Quick Start

```bash
# Test with a video file
python test_pipeline_alarms.py --camera /path/to/video.mp4 --duration 60

# Test with RTSP stream
python test_pipeline_alarms.py --camera rtsp://camera-ip:554/stream --duration 120
```

## Prerequisites

1. **MongoDB** (optional but recommended for reading alarms):
   ```bash
   docker run -d -p 27017:27017 --name safety_mongodb mongo:5.0
   ```

2. **Backend Service** (optional, for storing alarms):
   ```bash
   cd backend/services/event_service
   export MONGODB_URI=mongodb://localhost:27017/
   export MONGODB_DB_NAME=safety_compliance
   python main.py
   ```

## Usage

### Basic Usage

```bash
python test_pipeline_alarms.py --camera <video_path_or_url> [--duration <seconds>]
```

**Arguments:**
- `--camera`: Path to video file or stream URL (required)
- `--duration`: How long to run the pipeline in seconds (default: 60)

### Examples

**Test with local video file:**
```bash
python test_pipeline_alarms.py --camera /path/to/test_video.mp4 --duration 60
```

**Test with RTSP camera:**
```bash
python test_pipeline_alarms.py --camera rtsp://192.168.1.100:554/stream --duration 120
```

**Test with HTTP stream:**
```bash
python test_pipeline_alarms.py --camera http://192.168.1.100:8080/video --duration 90
```

## What It Does

1. **Creates test configuration** with one camera
2. **Initializes pipeline** with CPU detection
3. **Starts processing** for specified duration
4. **Monitors progress** (prints stats every 10 seconds)
5. **Stops pipeline** gracefully
6. **Reads alarms** from MongoDB database
7. **Prints all alarms** with details

## Output

The script will show:

1. **Initialization**: Config creation, MongoDB connection
2. **Processing stats**: Frames processed, FPS, pending events
3. **Alarm details**: All alarms generated during test
4. **Final statistics**: Total frames, average FPS, events pending

### Example Output

```
============================================================
Starting Pipeline Test
============================================================
Connecting to MongoDB...
Initial alarm count in database: 0
Initializing pipeline with config: configs/test_pipeline_single_camera.yaml
Starting pipeline...
Pipeline running. Processing for 60 seconds...
Stats: frames=450, fps=15.2, events_pending=2
...
Stopping pipeline...
============================================================
Reading Alarms from Database
============================================================

Total alarms generated: 5
Time range: 2025-12-24 19:00:00 to 2025-12-24 19:01:00

============================================================
ALARM DETAILS
============================================================

--- Alarm 1 ---
ID: 507f1f77bcf86cd799439011
Camera: test_camera_1
Type: ppe_violation
Severity: high
Status: pending
Timestamp: 2025-12-24T19:00:15.123Z
Rule: hardhat_required
Details: Person detected without hardhat in restricted zone
```

## Troubleshooting

### No Alarms Generated

**Possible reasons:**
1. No violations in the video
2. Backend service not running (events uploaded via HTTP)
3. MongoDB not connected
4. Events not yet uploaded (wait longer after stopping)

**Solutions:**
- Start backend service to store events in MongoDB
- Check backend service logs
- Wait longer after pipeline stops (events upload asynchronously)

### MongoDB Connection Failed

**Solution:**
```bash
# Start MongoDB
docker run -d -p 27017:27017 --name safety_mongodb mongo:5.0

# Verify connection
python -c "from pymongo import MongoClient; c = MongoClient('localhost', 27017); print('Connected')"
```

### Pipeline Errors

**Check:**
- Video file exists and is readable
- Stream URL is accessible
- Models are downloaded (YOLOv8)
- Sufficient system resources

### Events Not in Database

**If using HTTP upload:**
- Ensure backend service is running
- Check backend service logs
- Verify backend URL in config: `http://localhost:8001`

**If using Kafka:**
- Ensure Kafka is running
- Check Kafka producer logs
- Verify Kafka configuration

## Advanced Usage

### Custom Configuration

Edit the generated config file:
```bash
# Config is created at: configs/test_pipeline_single_camera.yaml
# Edit to change detection settings, rules, etc.
```

### Monitor in Real-time

The script prints stats every 10 seconds. To see more detail, check the pipeline logs or modify the script to print more frequently.

### Test Multiple Cameras

Modify the script to add more cameras to the config, or run multiple instances with different camera paths.

## Integration with Production

This test script uses the same pipeline code as production:
- Same `SafetyComplianceEdge` class
- Same detection models
- Same rule engine
- Same event generation
- Same upload mechanism (HTTP/Kafka)

If this test works, the production pipeline will work the same way.

