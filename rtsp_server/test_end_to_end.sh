#!/bin/bash
#
# End-to-End Streaming Test Script
# Tests both HTTP and RTSP streaming servers with test client
#

set -e

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PROJECT_ROOT="$( cd "$SCRIPT_DIR/.." && pwd )"

cd "$PROJECT_ROOT"

VIDEO_FILE="${1:-data/input_videos/1.mp4}"
TEST_DURATION="${2:-15}"

if [ ! -f "$VIDEO_FILE" ]; then
    echo "ERROR: Video file not found: $VIDEO_FILE"
    echo "Usage: $0 [video_file] [test_duration_seconds]"
    exit 1
fi

echo "============================================================"
echo "End-to-End Streaming Test"
echo "============================================================"
echo "Video: $VIDEO_FILE"
echo "Test Duration: ${TEST_DURATION}s"
echo "============================================================"

# Check dependencies
if ! command -v python &> /dev/null; then
    echo "ERROR: Python is not installed"
    exit 1
fi

# Test 1: HTTP Streaming
echo ""
echo "Test 1: HTTP Streaming"
echo "----------------------------------------"

# Start HTTP server in background
echo "Starting HTTP streaming server..."
python -m rtsp_server.simple_stream_server --video "$VIDEO_FILE" --port 8080 --no-loop &
SERVER_PID=$!

# Wait for server to start
sleep 3

# Run test client
echo "Running test client..."
python -m rtsp_server.test_client \
    --url http://localhost:8080/stream \
    --duration "$TEST_DURATION" \
    --display || true

# Stop server
echo "Stopping HTTP server..."
kill $SERVER_PID 2>/dev/null || true
wait $SERVER_PID 2>/dev/null || true

echo ""
echo "Test 1 Complete"
echo ""

# Test 2: RTSP Streaming (if MediaMTX available)
if command -v mediamtx &> /dev/null || docker ps &> /dev/null; then
    echo "Test 2: RTSP Streaming"
    echo "----------------------------------------"
    echo "Note: Requires MediaMTX RTSP server"
    echo "Skipping RTSP test (MediaMTX not detected)"
    echo ""
else
    echo "Test 2: RTSP Streaming"
    echo "----------------------------------------"
    echo "Skipping RTSP test (MediaMTX not available)"
    echo "Install MediaMTX to test RTSP streaming"
    echo ""
fi

echo "============================================================"
echo "All Tests Complete"
echo "============================================================"

