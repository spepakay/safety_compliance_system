# RTSP/HTTP Streaming Server - Quick Start

## 🚀 Fastest Way to Start Streaming

### Option 1: Simple HTTP Streaming (Recommended for Quick Start)

Works immediately, no setup required:

```bash
# Start streaming a video file
python -m rtsp_server.simple_stream_server --video data/input_videos/1.mp4

# The server will start and show:
# Stream URL: http://localhost:8080/stream
```

**View the stream:**
- **VLC**: Open VLC → Media → Open Network Stream → Enter `http://localhost:8080/stream`
- **Browser**: Open `http://localhost:8080/stream` (if browser supports MP4)
- **OpenCV**: `cv2.VideoCapture('http://localhost:8080/stream')`

**Stop**: Press `Ctrl+C`

---

### Option 2: Interactive Mode (Upload Files on the Fly)

Start server in interactive mode, then upload files:

```bash
# Start interactive server
python -m rtsp_server.rtsp_server --interactive

# In the interactive prompt:
RTSP> upload data/input_videos/1.mp4
✓ Streaming: data/input_videos/1.mp4
  RTSP URL: rtsp://localhost:8554/test

RTSP> status
# Shows current status

RTSP> stop
# Stops current stream

RTSP> quit
# Exits server
```

---

### Option 3: Direct Stream (One Command)

```bash
# Stream video file directly (HTTP)
python -m rtsp_server.simple_stream_server --video data/input_videos/1.mp4 --port 8080

# Stream video file directly (RTSP - requires MediaMTX)
python -m rtsp_server.rtsp_server --video data/input_videos/1.mp4
```

---

## 📋 Common Use Cases

### Use Case 1: Stream to Test Camera System

```bash
# Start HTTP stream server
python -m rtsp_server.simple_stream_server --video data/input_videos/1.mp4 --port 8080

# In another terminal, test with OpenCV
python -c "import cv2; cap = cv2.VideoCapture('http://localhost:8080/stream'); ret, frame = cap.read(); print('Frame shape:', frame.shape)"
```

### Use Case 2: Stream Multiple Videos Sequentially

```bash
# Start interactive server
python -m rtsp_server.rtsp_server --interactive

# Upload different videos one after another
RTSP> upload video1.mp4
RTSP> stop
RTSP> upload video2.mp4
```

### Use Case 3: Stream with Custom Port

```bash
# Use custom port 9000
python -m rtsp_server.simple_stream_server --video video.mp4 --port 9000

# Stream URL: http://localhost:9000/stream
```

---

## 🔧 Troubleshooting

### Port Already in Use

```bash
# Use a different port
python -m rtsp_server.simple_stream_server --video video.mp4 --port 8081
```

### Video File Not Found

```bash
# Check file exists
ls -lh data/input_videos/1.mp4

# Use absolute path if needed
python -m rtsp_server.simple_stream_server --video /full/path/to/video.mp4
```

### Cannot Connect to Stream

1. Check server is running (look for "Server started" message)
2. Verify the URL is correct (check port number)
3. Test with: `curl -I http://localhost:8080/stream`
4. Check firewall settings

---

## 🧪 Testing Your Stream

### Quick Test

```bash
# In terminal 1: Start server
python -m rtsp_server.simple_stream_server --video data/input_videos/1.mp4

# In terminal 2: Test the stream
python -m rtsp_server.test_client --url http://localhost:8080/stream --duration 10
```

### Visual Test (See the Stream)

```bash
python -m rtsp_server.test_client \
    --url http://localhost:8080/stream \
    --duration 30 \
    --display
```

### Automated End-to-End Test

```bash
# Tests both server and client automatically
./rtsp_server/test_end_to_end.sh data/input_videos/1.mp4 15
```

## 📚 More Information

- Full documentation: See `rtsp_server/README.md`
- Test client docs: See `rtsp_server/TEST_CLIENT_README.md`
- RTSP setup: See MediaMTX installation in README
- API usage: See README for Python API examples

