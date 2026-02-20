# Dependency Notes

## MediaPipe and Protobuf Compatibility

There is a known dependency conflict between:
- `mediapipe==0.10.7` requires `protobuf<4,>=3.11`
- `tensorflow` requires `protobuf>=3.20.3,<5.0.0dev`

### Workaround

The hand detector uses MediaPipe, but the import may fail in environments with TensorFlow. Options:

1. **Use YOLOv8 Hand Detection** (recommended for production):
   ```yaml
   hand_detection:
     model_type: "yolov8_hand"
     model_path: "models/yolov8_hand.pt"
   ```

2. **Use separate environment** for food inspection pipeline without TensorFlow

3. **Use newer MediaPipe version** (if compatible):
   ```bash
   pip install mediapipe>=0.10.8
   ```

4. **Lazy import** - The code handles MediaPipe import errors gracefully and will fall back to YOLOv8 if MediaPipe is not available.

### Testing

The detector modules can be imported successfully even with the protobuf conflict. The actual MediaPipe initialization happens at runtime and will raise an error if there's an issue, which can be handled by the application.

## Recommended Setup

For production use, consider:
1. Training a custom YOLOv8 hand detection model
2. Using YOLOv8 for both hand and food detection
3. Avoiding MediaPipe if TensorFlow is required in the same environment

