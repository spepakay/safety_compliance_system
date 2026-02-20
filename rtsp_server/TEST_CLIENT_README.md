# Stream Test Client

Test client for validating RTSP and HTTP video streaming servers end-to-end.

## Features

- ✅ Test HTTP streams
- ✅ Test RTSP streams  
- ✅ Frame rate measurement (FPS)
- ✅ Frame timing statistics
- ✅ Error detection and reporting
- ✅ Optional frame display (visual validation)
- ✅ Optional frame saving (for debugging)
- ✅ Configurable test duration
- ✅ Connection timeout handling

## Quick Start

### Basic Test (HTTP Stream)

```bash
# Start streaming server in one terminal
python -m rtsp_server.simple_stream_server --video data/input_videos/1.mp4

# In another terminal, run test client
python -m rtsp_server.test_client --url http://localhost:8080/stream --duration 10
```

### Test with Display (Visual Validation)

```bash
python -m rtsp_server.test_client \
    --url http://localhost:8080/stream \
    --duration 30 \
    --display
```

Press `Q` to quit early.

### Test RTSP Stream

```bash
# Start RTSP server (requires MediaMTX)
# Then test:
python -m rtsp_server.test_client --url rtsp://localhost:8554/test --duration 10
```

### Save Frames for Analysis

```bash
python -m rtsp_server.test_client \
    --url http://localhost:8080/stream \
    --duration 5 \
    --save-frames \
    --output-dir test_frames
```

## Command Line Options

```
--url, -u URL          Stream URL (rtsp:// or http://) [required]
--duration, -d SECONDS Test duration in seconds (default: 10)
--frames, -f COUNT     Maximum frames to test
--display              Display frames in window (press Q to quit)
--save-frames          Save frames to disk
--output-dir DIR       Directory to save frames (default: test_frames)
--timeout SECONDS      Connection timeout (default: 10)
--debug                Enable debug logging
```

## Examples

### Example 1: Quick Connection Test

```bash
# Test connection and read 100 frames
python -m rtsp_server.test_client \
    --url http://localhost:8080/stream \
    --frames 100
```

### Example 2: Performance Test

```bash
# Test for 30 seconds and measure performance
python -m rtsp_server.test_client \
    --url http://localhost:8080/stream \
    --duration 30
```

Output shows:
- Frames received
- Average FPS
- Frame timing statistics (min, max, average, std dev)
- Errors encountered

### Example 3: Visual Validation

```bash
# Display stream with overlay statistics
python -m rtsp_server.test_client \
    --url http://localhost:8080/stream \
    --duration 60 \
    --display
```

Overlay shows:
- Frame count
- Current FPS
- Elapsed time
- Average frame time

### Example 4: Debugging Failed Streams

```bash
# Save frames and enable debug logging
python -m rtsp_server.test_client \
    --url http://localhost:8080/stream \
    --duration 10 \
    --save-frames \
    --output-dir debug_frames \
    --debug
```

## Test Report

The test client generates a comprehensive report:

```
============================================================
STREAM TEST REPORT
============================================================
Stream URL: http://localhost:8080/stream
Success: ✓ YES

Statistics:
  Frames Received: 300
  Duration: 30.00 seconds
  Average FPS: 10.00

Frame Timing:
  Average: 100.00 ms
  Min: 95.23 ms
  Max: 150.45 ms
  Std Dev: 10.23 ms

Errors: 0
============================================================
```

## End-to-End Test Script

Use the automated end-to-end test script:

```bash
# Test HTTP streaming (15 seconds)
./rtsp_server/test_end_to_end.sh data/input_videos/1.mp4 15

# Or use defaults
./rtsp_server/test_end_to_end.sh
```

This script:
1. Starts the streaming server
2. Runs the test client
3. Stops the server
4. Reports results

## Integration with CI/CD

The test client exits with:
- Exit code 0: Test passed (frames received, no errors)
- Exit code 1: Test failed (connection failed, errors occurred)

Example CI integration:

```bash
python -m rtsp_server.test_client --url http://localhost:8080/stream --duration 10
if [ $? -eq 0 ]; then
    echo "Stream test passed"
else
    echo "Stream test failed"
    exit 1
fi
```

## Troubleshooting

### Connection Timeout

If connection times out:

1. Check server is running:
   ```bash
   curl -I http://localhost:8080/stream
   ```

2. Increase timeout:
   ```bash
   python -m rtsp_server.test_client --url http://localhost:8080/stream --timeout 30
   ```

3. Check firewall/network settings

### No Frames Received

1. Verify stream URL is correct
2. Check server logs for errors
3. Test with `--display` to see what's happening
4. Enable `--debug` for detailed logs

### Low FPS

If FPS is lower than expected:

1. Check network bandwidth
2. Verify video file FPS matches expectations
3. Check server performance
4. Review frame timing statistics in report

### RTSP Connection Issues

RTSP streams may require:

1. MediaMTX or similar RTSP server running
2. Network configuration (firewall rules)
3. Authentication credentials (if required)
4. TCP transport: `rtsp://server:port/path?transport=tcp`

## API Usage (Python)

```python
from rtsp_server.test_client import StreamTestClient

# Create client
client = StreamTestClient('http://localhost:8080/stream')

# Connect
if client.connect(timeout=10.0):
    # Test stream
    report = client.test_stream(
        duration=30.0,
        display=True
    )
    
    # Check results
    if report['success']:
        print(f"Test passed: {report['average_fps']:.2f} FPS")
    else:
        print(f"Test failed: {report['errors']}")
    
    # Disconnect
    client.disconnect()
```

Or use context manager:

```python
with StreamTestClient('http://localhost:8080/stream') as client:
    if client.connect():
        report = client.test_stream(duration=10.0)
        print_report(report)
```

## Performance Benchmarks

Expected performance:

| Connection Type | Latency | FPS Accuracy |
|----------------|---------|--------------|
| HTTP (local)   | <50ms   | ±1 FPS       |
| RTSP (local)   | <100ms  | ±2 FPS       |
| HTTP (remote)  | <200ms  | ±3 FPS       |
| RTSP (remote)  | <300ms  | ±5 FPS       |

Frame timing should be consistent (low std dev) for smooth playback.

