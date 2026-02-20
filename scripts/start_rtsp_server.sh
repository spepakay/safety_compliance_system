#!/bin/bash
#
# Start RTSP Server Script
# Quick start script for RTSP video streaming server
#

set -e

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PROJECT_ROOT="$( cd "$SCRIPT_DIR/.." && pwd )"

cd "$PROJECT_ROOT"

# Default values
HOST="${RTSP_HOST:-0.0.0.0}"
PORT="${RTSP_PORT:-8554}"
MOUNT_PATH="${RTSP_MOUNT_PATH:-/test}"
VIDEO_FILE="${1:-}"
INTERACTIVE="${2:-}"

echo "============================================================"
echo "RTSP Video Streaming Server"
echo "============================================================"

# Check if FFmpeg is installed
if ! command -v ffmpeg &> /dev/null; then
    echo "ERROR: FFmpeg is not installed"
    echo "Install with: sudo apt-get install ffmpeg"
    exit 1
fi

# Check Python environment
if ! command -v python &> /dev/null; then
    echo "ERROR: Python is not installed"
    exit 1
fi

# If video file provided, stream it directly
if [ -n "$VIDEO_FILE" ]; then
    echo "Streaming video: $VIDEO_FILE"
    echo "RTSP URL: rtsp://localhost:$PORT$MOUNT_PATH"
    echo ""
    python -m rtsp_server.rtsp_server \
        --host "$HOST" \
        --port "$PORT" \
        --mount-path "$MOUNT_PATH" \
        --video "$VIDEO_FILE"
elif [ "$INTERACTIVE" = "interactive" ] || [ "$INTERACTIVE" = "-i" ]; then
    echo "Starting in interactive mode..."
    echo "RTSP URL: rtsp://localhost:$PORT$MOUNT_PATH"
    echo ""
    python -m rtsp_server.rtsp_server \
        --host "$HOST" \
        --port "$PORT" \
        --mount-path "$MOUNT_PATH" \
        --interactive
else
    echo "Usage:"
    echo "  $0 <video_file>              - Stream a video file"
    echo "  $0 interactive               - Start in interactive mode"
    echo ""
    echo "Examples:"
    echo "  $0 data/input_videos/1.mp4"
    echo "  $0 interactive"
    echo ""
    echo "Environment variables:"
    echo "  RTSP_HOST        - Host to bind (default: 0.0.0.0)"
    echo "  RTSP_PORT        - Port (default: 8554)"
    echo "  RTSP_MOUNT_PATH  - Mount path (default: /test)"
    exit 0
fi

