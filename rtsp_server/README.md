# RTSP Server for Video File Streaming

A simple RTSP server that streams video files to RTSP clients using FFmpeg.

## Features

- Stream video files via RTSP protocol
- Interactive mode for uploading/selecting files
- Command-line interface
- Loop video playback
- Configurable FPS override
- YAML configuration support

## Requirements

- FFmpeg must be installed
  ```bash
  # Ubuntu/Debian
  sudo apt-get install ffmpeg
  
  # macOS
  brew install ffmpeg
  ```

**Note on RTSP:** For RTSP streaming, you need an RTSP server running. Options:
1. **MediaMTX (recommended)**: Install and run MediaMTX server
2. **HTTP Streaming**: Use the HTTP streaming alternative (no server needed)

See "Alternative: HTTP Streaming" section below for a simpler solution that works immediately.

## Usage

### Basic Usage - Stream a Video File

```bash
# Stream a video file immediately
python -m rtsp_server.rtsp_server --video data/input_videos/1.mp4

# With custom port and mount path
python -m rtsp_server.rtsp_server --video video.mp4 --port 8555 --mount-path /stream
```

### Interactive Mode - Upload Files

```bash
# Start server in interactive mode
python -m rtsp_server.rtsp_server --interactive

# Then use commands:
# upload <file_path>  - Upload and stream a video file
# stop                - Stop current stream
# status              - Show server status
# quit/exit           - Exit server
```

### Configuration File

```bash
# Use configuration file
python -m rtsp_server.rtsp_server --config configs/rtsp_config.yaml --video video.mp4
```

## Examples

### Example 1: Stream Video File

```bash
python -m rtsp_server.rtsp_server --video data/input_videos/1.mp4
```

Output:
```
RTSP URL: rtsp://localhost:8554/test
```

You can then connect to this URL using:
- VLC Media Player: `rtsp://localhost:8554/test`
- FFplay: `ffplay rtsp://localhost:8554/test`
- OpenCV: `cv2.VideoCapture('rtsp://localhost:8554/test')`

### Example 2: Interactive Mode

```bash
python -m rtsp_server.rtsp_server --interactive
```

```
============================================================
RTSP Video Streaming Server
============================================================
RTSP URL: rtsp://localhost:8554/test
Host: 0.0.0.0, Port: 8554
============================================================

Commands:
  upload <file_path>  - Upload and stream a video file
  stop                - Stop current stream
  status              - Show server status
  quit/exit           - Exit server

RTSP> upload data/input_videos/1.mp4
✓ Streaming: data/input_videos/1.mp4
  RTSP URL: rtsp://localhost:8554/test

RTSP> status

Status:
  RTSP URL: rtsp://localhost:8554/test
  Streaming: True
  Current Video: data/input_videos/1.mp4

RTSP> stop
✓ Stream stopped

RTSP> quit
```

### Example 3: Custom Port and Path

```bash
python -m rtsp_server.rtsp_server \
  --port 8555 \
  --mount-path /my_stream \
  --video video.mp4
```

This creates: `rtsp://localhost:8555/my_stream`

## Testing the Stream

### Using Test Client (Recommended)

The included test client provides comprehensive validation:

```bash
# Test HTTP stream
python -m rtsp_server.test_client --url http://localhost:8080/stream --duration 10

# Test with visual display
python -m rtsp_server.test_client --url http://localhost:8080/stream --duration 30 --display

# Test RTSP stream
python -m rtsp_server.test_client --url rtsp://localhost:8554/test --duration 10
```

See `TEST_CLIENT_README.md` for detailed test client documentation.

### Using VLC

1. Open VLC Media Player
2. Go to: Media → Open Network Stream
3. Enter: `http://localhost:8080/stream` (HTTP) or `rtsp://localhost:8554/test` (RTSP)
4. Click Play

### Using FFplay

```bash
# HTTP stream
ffplay http://localhost:8080/stream

# RTSP stream
ffplay rtsp://localhost:8554/test
```

### Using OpenCV (Python)

```python
import cv2

cap = cv2.VideoCapture('http://localhost:8080/stream')  # HTTP
# or
cap = cv2.VideoCapture('rtsp://localhost:8554/test')    # RTSP

while True:
    ret, frame = cap.read()
    if not ret:
        break
    
    cv2.imshow('Stream', frame)
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()
```

### Using FFmpeg

```bash
# HTTP stream
ffmpeg -i http://localhost:8080/stream -c copy output.mp4

# RTSP stream
ffmpeg -i rtsp://localhost:8554/test -c copy output.mp4
```

## Command-Line Options

```
--host HOST          Host to bind to (default: 0.0.0.0)
--port PORT          RTSP port (default: 8554)
--mount-path PATH    RTSP mount path (default: /test)
--video PATH         Video file to stream immediately
--loop               Loop video when it ends (default: True)
--no-loop            Do not loop video
--fps FPS            Override video FPS
--config PATH        Configuration YAML file
--interactive, -i    Run in interactive mode
--debug              Enable debug logging
```

## Configuration File Format

```yaml
# configs/rtsp_config.yaml
host: '0.0.0.0'
port: 8554
mount_path: '/test'
loop: true
fps: null  # null = use video's FPS
video: null  # Optional: video file to stream on startup
```

## API Usage (Python)

```python
from rtsp_server.rtsp_server import RTSPFileServer

# Create server
server = RTSPFileServer(
    host='0.0.0.0',
    port=8554,
    mount_path='/test',
    rtsp_path='/test'
)

# Stream a file
server.stream_file('video.mp4', loop=True)

# Check status
status = server.get_status()
print(f"Streaming: {status['streaming']}")
print(f"RTSP URL: {status['rtsp_url']}")

# Stop stream
server.stop_stream()
```

## Troubleshooting

### FFmpeg Not Found

If you get an error about FFmpeg not being found:

```bash
# Ubuntu/Debian
sudo apt-get install ffmpeg

# macOS
brew install ffmpeg

# Verify installation
ffmpeg -version
```

### Port Already in Use

If port 8554 is already in use, specify a different port:

```bash
python -m rtsp_server.rtsp_server --port 8555 --video video.mp4
```

### Cannot Connect to Stream

1. Check if server is running
2. Verify RTSP URL is correct
3. Check firewall settings
4. Ensure video file exists and is readable
5. Check FFmpeg logs for errors

### Video Not Looping

Use `--loop` flag explicitly:

```bash
python -m rtsp_server.rtsp_server --video video.mp4 --loop
```

## Alternative: HTTP Streaming (Simpler)

If you don't want to set up an RTSP server, use the HTTP streaming alternative:

```bash
# Stream via HTTP (works immediately, no server setup needed)
python -m rtsp_server.http_streamer --video data/input_videos/1.mp4 --port 8080

# View stream
# VLC: http://localhost:8080/stream
# ffplay: ffplay http://localhost:8080/stream
```

HTTP streaming works out of the box without requiring an RTSP server.

## Setting Up RTSP Server (MediaMTX)

For true RTSP streaming, install MediaMTX:

```bash
# Download MediaMTX (Linux)
wget https://github.com/bluenviron/mediamtx/releases/latest/download/mediamtx_v0.23.0_linux_amd64.tar.gz
tar -xzf mediamtx_v0.23.0_linux_amd64.tar.gz
./mediamtx

# Or use Docker
docker run --rm -it --network=host bluenviron/mediamtx
```

Then stream your video:

```bash
python -m rtsp_server.rtsp_server --video video.mp4
```

## Notes

- RTSP streaming requires an RTSP server (like MediaMTX) to be running
- HTTP streaming works immediately without any server setup
- Video files are streamed by copying the codec (no re-encoding) for efficiency
- The server can handle one stream at a time
- To stream multiple files simultaneously, run multiple server instances on different ports

