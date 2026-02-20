# Performance Results

## Demo Run: Video File Processing

**Date**: 2025-12-17

### Test Configuration
- **Video**: data/input_videos/1.mp4
- **Resolution**: 1920x1088
- **Source FPS**: 24.0
- **Total Frames**: 192
- **Device**: CPU

### Performance Metrics

| Metric | Value |
|--------|-------|
| **Average FPS** | **12.3** |
| Processing Time | 15.6 seconds |
| Frames Processed | 192 |

### Detection Results

| Category | Count |
|----------|-------|
| Total Events | 17 |
| High Severity | 8 |
| Medium Severity | 9 |

### Events by Rule

| Rule | Events |
|------|--------|
| Hardhat Required | 8 |
| Safety Vest Required | 9 |

### Components Used
- Object Detector: YOLOv8n (CPU)
- PPE Detector: Fallback mode (no trained model)
- Vehicle Detector: Shared object detector
- Tracker: ByteTrack
- Zones: 2 (Loading Zone, Warehouse Floor)
- Rules: 4 active rules

### Command Used
```bash
python scripts/demo/run_video_demo.py --video data/input_videos/1.mp4 --output data/1_annotated.mp4 --no-display
```

### Output Files
- Annotated video: `data/1_annotated.mp4`
- Events JSON: `1_events.json`
