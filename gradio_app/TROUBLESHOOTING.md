# Troubleshooting Guide

## Pipeline Stops Unexpectedly

If the pipeline starts but then stops after a few seconds, check the following:

### 1. Check Pipeline Logs

In the **Pipeline Control** tab:
- Click "Refresh Status & Logs" button
- Look for error messages in the logs
- Check for lines starting with `[STDERR]` or containing `ERROR` or `Fatal`

### 2. Common Issues

#### Video Files Not Found
- **Symptom**: Pipeline starts then stops, logs show "Failed to read frame"
- **Cause**: Video file path is incorrect or file was deleted
- **Solution**: 
  - Verify video file exists: Check the path in camera configuration
  - For uploaded files: Files in `/tmp/gradio/` are temporary - copy to permanent location
  - Update camera path to permanent location

#### Device Config Error
- **Symptom**: `'str' object has no attribute 'get'` error
- **Cause**: Config format issue (should be fixed now)
- **Solution**: Delete `configs/gradio_pipeline_config.yaml` and restart pipeline

#### Kafka Connection Errors
- **Symptom**: Many Kafka connection errors in logs
- **Cause**: Kafka is not running
- **Solution**: 
  - This is OK - pipeline will use HTTP fallback
  - To eliminate errors: Start Kafka or disable in config (`kafka.enabled: false`)

#### Camera Connection Failures
- **Symptom**: Pipeline runs but no frames processed
- **Cause**: Cannot connect to camera/stream
- **Solution**:
  - Verify stream path/URL is correct
  - For local files: Ensure file exists and is readable
  - For RTSP/HTTP: Check network connectivity

### 3. Debugging Steps

1. **Check Pipeline Status**:
   - Go to Pipeline Control tab
   - Click "Refresh Status & Logs"
   - Review the status and recent logs

2. **Verify Camera Configuration**:
   - Go to Admin tab
   - Check camera list
   - Verify stream paths are correct

3. **Test Video Files**:
   ```bash
   # Check if video file exists
   ls -la /path/to/video.mp4
   
   # Test with OpenCV
   python -c "import cv2; cap = cv2.VideoCapture('/path/to/video.mp4'); print('Opened:', cap.isOpened())"
   ```

4. **Check System Resources**:
   - Ensure enough CPU/memory available
   - Check disk space for temporary files

### 4. Getting More Information

To get detailed error information:

1. **Check Pipeline Logs** in the UI (Pipeline Control tab)
2. **Check Application Logs** in terminal where Gradio app is running
3. **Test Pipeline Manually**:
   ```bash
   python -m edge.app.main --config configs/gradio_pipeline_config.yaml
   ```

### 5. Common Error Messages

- **"Pipeline process exited immediately"**: Check logs for initialization errors
- **"Failed to initialize Kafka producer"**: Normal if Kafka not running (uses HTTP fallback)
- **"Camera stream stopped"**: Camera connection failed - check stream path
- **"Fatal error: ..."**: Check the specific error message in logs

### 6. Video File Management

**Important**: Gradio uploads files to `/tmp/gradio/` which are temporary. For production use:

1. **Copy uploaded files to permanent location**:
   ```python
   import shutil
   shutil.copy(uploaded_file, '/path/to/permanent/location/video.mp4')
   ```

2. **Or use directory-based storage**:
   - Upload videos to a permanent directory
   - Reference that directory in camera config

### 7. Pipeline Status Indicators

- **Green (Processing)**: Pipeline is running and processing frames
- **Yellow (Running Idle)**: Pipeline is running but not processing
- **Red (Stopped)**: Pipeline is stopped or crashed

Check the Pipeline Control tab for detailed status and logs.

