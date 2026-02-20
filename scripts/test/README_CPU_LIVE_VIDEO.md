# CPU Live Video Test

This test validates the safety compliance system running in CPU mode with live video streaming from `simple_stream_server`.

## Purpose

- Test CPU-only inference performance
- Validate HTTP stream integration
- Measure FPS and processing metrics
- Ensure system works without GPU

## Prerequisites

1. Video file to test with (e.g., `data/input_videos/1.mp4`)
2. CPU-only dependencies installed: `pip install -r requirements_cpu.txt`
3. Models available (at minimum: `yolov8n.pt`)

## Usage

### Basic Test (60 seconds)

```bash
python scripts/test/test_cpu_live_video.py --video data/input_videos/1.mp4
```

### Custom Duration

```bash
python scripts/test/test_cpu_live_video.py \
    --video data/input_videos/1.mp4 \
    --duration 120
```

### Custom Port

```bash
python scripts/test/test_cpu_live_video.py \
    --video data/input_videos/1.mp4 \
    --port 8081
```

### Save Results

```bash
python scripts/test/test_cpu_live_video.py \
    --video data/input_videos/1.mp4 \
    --output results/cpu_test_results.json
```

## What It Does

1. **Starts `simple_stream_server`** in the background on port 8080 (default)
2. **Creates temporary CPU configuration** with:
   - `device: 'cpu'` forced
   - Camera pointing to `http://localhost:8080/stream`
3. **Initializes edge application** in CPU mode
4. **Runs for specified duration** collecting:
   - Frames processed
   - Average FPS
   - Events detected
   - Performance metrics
5. **Cleans up** and prints results

## Expected Performance

On CPU-only systems:
- **Good**: > 10 FPS
- **Acceptable**: 5-10 FPS
- **Poor**: < 5 FPS

Note: CPU performance is significantly slower than GPU but sufficient for testing.

## Troubleshooting

### Port Already in Use

```bash
# Use different port
python scripts/test/test_cpu_live_video.py --video video.mp4 --port 8081
```

### Video File Not Found

```bash
# Check file exists
ls -lh data/input_videos/1.mp4

# Use absolute path if needed
python scripts/test/test_cpu_live_video.py --video /full/path/to/video.mp4
```

### Server Fails to Start

- Check if port is available: `lsof -i :8080`
- Check Python path: `which python`
- Check `rtsp_server` module is importable

## Output

The test generates:
1. **Console output**: Real-time stats and final summary
2. **JSON file**: Detailed results (timestamped filename or custom)

Example output:
```json
{
  "start_time": 1234567890.123,
  "end_time": 1234567950.456,
  "duration": 60.333,
  "frames_processed": 900,
  "events_detected": 5,
  "average_fps": 14.9,
  "cpu_mode": true,
  "stream_url": "http://localhost:8080/stream",
  "video_file": "data/input_videos/1.mp4"
}
```

