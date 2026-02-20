# Safety Compliance System - Demo Scripts

This directory contains demo scripts for testing and demonstrating the safety compliance system.

## Quick Start

### Option 1: Synthetic Demo (No Models Required)

The fastest way to see the system in action without any pre-trained models:

```bash
# Run with display window
python scripts/demo/run_synthetic_demo.py

# Run with output video
python scripts/demo/run_synthetic_demo.py --output demo_output.mp4

# Try different scenarios
python scripts/demo/run_synthetic_demo.py --scenario ppe_violations
python scripts/demo/run_synthetic_demo.py --scenario proximity
python scripts/demo/run_synthetic_demo.py --scenario busy

# Longer duration
python scripts/demo/run_synthetic_demo.py --duration 60
```

### Option 2: Video Demo (Requires YOLOv8)

Process a real video file through the detection pipeline:

```bash
# Basic usage
python scripts/demo/run_video_demo.py --video path/to/your/video.mp4

# With output video
python scripts/demo/run_video_demo.py --video input.mp4 --output output.mp4

# With custom config
python scripts/demo/run_video_demo.py --video input.mp4 --config configs/demo/demo_config.yaml

# Without display (headless)
python scripts/demo/run_video_demo.py --video input.mp4 --no-display
```

### Option 3: Generate Test Video

Generate a synthetic test video for later processing:

```bash
# Generate default video
python scripts/demo/generate_synthetic_video.py --output test_video.mp4

# Different scenarios
python scripts/demo/generate_synthetic_video.py --output test.mp4 --scenario proximity
python scripts/demo/generate_synthetic_video.py --output test.mp4 --scenario ppe_violation

# Custom duration and resolution
python scripts/demo/generate_synthetic_video.py --output test.mp4 --duration 60 --width 1920 --height 1080
```

## Demo Scenarios

| Scenario | Description |
|----------|-------------|
| `default` | Mixed scene with compliant and non-compliant workers, vehicles |
| `ppe_violations` | Multiple workers without required PPE equipment |
| `proximity` | Vehicles approaching workers, triggers proximity alerts |
| `busy` | High-activity scene with many workers and vehicles |

## Output Files

Each demo run generates:

1. **Events JSON** (`*_events.json`) - All detected violations with details:
   - Timestamp and frame number
   - Rule that triggered
   - Severity level
   - Involved track IDs and bounding boxes
   - Zone information

2. **Output Video** (optional) - Annotated video showing:
   - Zone overlays
   - Person detection with PPE status
   - Vehicle detection
   - Proximity lines
   - Violation banners

## Controls

During live display:
- **Q** - Quit demo
- **Space** - Pause/Resume

## Configuration

Edit `configs/demo/demo_config.yaml` to customize:
- Detection thresholds
- Zone definitions (polygon coordinates)
- Rule parameters (PPE requirements, proximity thresholds)
- Cooldown times

## Requirements

- Python 3.8+
- OpenCV (`pip install opencv-python`)
- NumPy (`pip install numpy`)

For video demo with real detection:
- PyTorch
- Ultralytics (`pip install ultralytics`)
- YOLOv8 model (auto-downloaded on first run)
