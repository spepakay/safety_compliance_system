# Camera Feeds Feature

## Overview

The Camera Feeds feature allows you to view live video streams from all added cameras directly in the Gradio UI. You can see whether the pipeline is processing frames in real-time.

## Features

### Live Camera Feed Display
- View video feeds from all enabled cameras
- Automatic frame updates
- Support for multiple stream types:
  - **Local Files**: Video files from your file system
  - **Directories**: Cycle through videos in a directory
  - **RTSP Streams**: Network camera streams
  - **HTTP Streams**: Web-based video streams

### Pipeline Processing Status
- Visual indicator showing if pipeline is processing frames
- Real-time FPS display
- Status colors:
  - **Green**: Pipeline is actively processing
  - **Yellow**: Pipeline is running but idle
  - **Red**: Pipeline is stopped

### Camera Status Information
- Camera name and site
- Stream status (streaming/stopped/error)
- FPS (frames per second)
- Processing indicator (✓ or ✗)

## Usage

### Adding a Camera

1. Go to the **Admin** tab
2. Fill in camera details:
   - Site Name
   - Camera Name
   - Stream Type (local_file, directory, rtsp, or http)
   - Stream Path/URL
3. Click "Add Camera"
4. The camera will automatically appear in the **Camera Feeds** tab

### Viewing Camera Feeds

1. Go to the **Camera Feeds** tab
2. Click "Refresh Feeds" to update the display
3. You'll see:
   - Grid of camera feeds (2 columns)
   - Pipeline status at the top
   - Camera status information below

### Pipeline Processing

- When the pipeline is running and processing frames, you'll see:
  - Green indicator: "Processing"
  - FPS information
  - Processing checkmark (✓) for each camera

- When the pipeline is stopped:
  - Red indicator: "Stopped"
  - No processing checkmarks

## Stream Types

### Local File
- **Stream Type**: `local_file`
- **Path**: Full path to video file (e.g., `/path/to/video.mp4`)
- **Behavior**: Loops the video continuously

### Directory
- **Stream Type**: `directory`
- **Path**: Path to directory containing videos
- **Behavior**: Cycles through all video files in the directory

### RTSP Stream
- **Stream Type**: `rtsp`
- **Path**: RTSP URL (e.g., `rtsp://192.168.1.100:554/stream`)
- **Behavior**: Connects to network camera stream

### HTTP Stream
- **Stream Type**: `http`
- **Path**: HTTP/HTTPS URL (e.g., `http://192.168.1.100:8080/video`)
- **Behavior**: Connects to HTTP video stream

## Configuration

Edit `gradio_app/config/app_config.yaml`:

```yaml
streaming:
  update_interval: 0.1  # seconds between frame updates
  max_fps: 10           # Maximum FPS for UI display
  frame_width: 640      # Display width
  frame_height: 480     # Display height
  show_overlay: true     # Show status overlay on frames
```

## Troubleshooting

### No Feed Available
- Check that the camera is enabled in the Admin tab
- Verify the stream path/URL is correct
- For local files: Ensure file exists and is readable
- For RTSP/HTTP: Check network connectivity

### Pipeline Not Processing
- Start the pipeline from the Pipeline Control tab
- Ensure cameras are enabled
- Check pipeline logs for errors

### Low FPS
- Reduce `max_fps` in configuration
- Check system resources
- For local files: Ensure video file is not corrupted

## Technical Details

- Frames are captured in separate threads per camera
- Frames are converted to JPEG for efficient web display
- Frame rate is limited to prevent UI overload
- Processing status is monitored from the pipeline controller

