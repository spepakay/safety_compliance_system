# System Architecture & Code Flow Documentation

## 1. System Overview
The Safety Compliance System is an Edge Node application designed to ingest video streams, detect safety violations (e.g., missing PPE, unauthorized entry), and generate alerts with video evidence.

**Core Pipeline:**
`Input (RTSP) -> Decode -> Detect -> Track -> Evaluate Rules -> Alert/Export`

---

## 2. Execution Entry Point: `edge/app/main.py`
The `SafetyComplianceEdge` class is the heart of the application. It initializes all components and sets up the threading model.

### 2.1 Initialization (`__init__` & `initialize`)
1.  **Config Loading**: Parses `example_edge_config.yaml`.
2.  **Component Lazy Loading**: Components like `CameraManager`, `ObjectDetector`, and `RuleEngine` are instantiated.
3.  **Pipeline Selection**: Supports 'safety' (default) or 'food_inspection' pipelines.

### 2.2 The Processing Loop (`_on_frame` & `_process_frame_safety`)
The application uses a **callback-driven** architecture for frame ingestion, but shifts to a **thread pool** for processing to prevent blocking the frame capture.

1.  **Ingestion**: `CameraManager` calls `_on_frame`.
2.  **Buffering**: Frame is immediately added to `MultiCameraFrameBuffer` (for potential event clips).
3.  **Dispatch**: The frame is submitted to `self._frame_executor` (ThreadPoolExecutor).
4.  **Processing Logic (`_process_frame_safety`)**:
    *   **Step 1: Detection**: `ObjectDetector` identifies Persons & Vehicles.
    *   **Step 2: Tracking**: `MultiObjectTracker` assigns IDs and smoothing.
    *   **Step 3: Matching**: Detections are matched back to Tracks.
    *   **Step 4: Specialized Detection**: PPE compliance and Environment hazards.
    *   **Step 5: Rule Evaluation**: Logic checks against state.
    *   **Step 6: Actions**: Violation handling.

---

## 3. Module Deep Dives

### 3.1 Data Ingestion: `edge/app/camera_manager.py`
**Role**: Robust RTSP stream handling with auto-reconnection.
*   **`CameraManager`**: Orchestrator maintaining a dictionary of `CameraStream` objects.
*   **`CameraStream` Internal Loop**:
    *   Runs in a daemon thread `_capture_loop`.
    *   Uses `cv2.VideoCapture` with exponential backoff for reconnection.
    *   Enforces `target_fps` using frame skipping/sleeping.
    *   Puts frames into a size-limited `queue.Queue` to prevent memory leaks.

### 3.2 Object Detection: `edge/detectors/object_detector.py`
**Role**: Primary inference engine for finding actors (Persions, Vehicles) in the scene.
*   **Method**: `detect(frame)`
*   **Thread Safety**: Uses `self._detect_lock` (threading.Lock) to serialize access to the GPU/Inference engine.
*   **Backends**:
    *   **YOLO**: Uses `ultralytics.YOLO`.
    *   **ONNX**: Uses `onnxruntime.InferenceSession` for optimized deployment.
*   **Post-Processing**: Applies Non-Maximum Suppression (NMS) and standardizes output to `[{'bbox':..., 'class_name':..., 'confidence':...}]`.

### 3.3 Multi-Object Tracking: `edge/tracking/bytetrack.py`
**Role**: Maintains object identity across frames. Essential for rules requiring duration (e.g., "loitering").
*   **Wrapper**: `MultiObjectTracker` converts dict-based detections to numpy arrays (`Nx6`) for the tracker and maps results back to preserve metadata.
*   **Algorithm (ByteTrack)**:
    1.  **High-Confidence Matching**: Detections with high scores (>0.5) are matched against existing tracks using IoU.
    2.  **Low-Confidence Recovery**: Remaining unmatched tracks are compared against low-score detections (>0.1). This "rescues" objects that are temporarily occluded or blurry.
    3.  **Motion Model**: Uses simple linear velocity estimation (`history[-1] - history[-2]`) to predict next position.

### 3.4 PPE Detection: `edge/detectors/ppe_detector.py`
**Role**: Verifies safety gear compliance based on context.
*   **Input**: Full frame + Person Bounding Box + Zone IDs + Role.
*   **Logic (`check_compliance`)**:
    1.  **Requirement Resolution**: Merges default requirements with Zone-specific overrides and Role-specific overrides.
    2.  **Cropping**: Extracts the person from the frame (with padding).
    3.  **Inference**: Runs a specialized PPE model on the *crop*.
    4.  **Verification**: Checks if required classes (e.g., 'helmet', 'vest') are present in detection results.
    5.  **Status**: Returns `compliant` (boolean) and list of `violations`.

### 3.5 Smoke & Fire Detection: `edge/detectors/smoke_fire_detector.py`
**Role**: Environmental hazard monitoring with high false-positive rejection.
*   **Features**:
    *   **Temporal Consistency**: Uses a `detection_history` buffer (default 10 frames). A hazard must be consistent spatially (IoU > 0.3) for 30% of the window to trigger.
    *   **Severity Assessment**: Calculates `area_ratio` (hazard area / frame area) to classify as Critical, High, or Medium.
    *   **Fallback**: Includes HSV color-based logic (Red/Orange range) if model inference fails.

### 3.6 Logic Engine: `edge/rules/rule_engine.py` & `zone_rules.py`
**Role**: Determines violations based on state.
*   **`ZoneManager`**: Uses Ray-Casting algorithm (`_point_in_polygon`) to check if object coordinates fall within defined polygon zones.
*   **`RuleEngine`**:
    *   Evaluates conditions like `PPE_MISSING` or `ZONE_ENTRY`.
    *   **Temporal Smoother**: Ensures a violation state persists for $N$ consecutive frames before raising an alarm, preventing flickering.
    *   **Cooldowns**: Manages alert frequency per rule/object to avoid alarm fatigue.

### 3.7 Buffering: `edge/buffering/frame_buffer.py`
**Role**: Video evidence retention.
*   **Structure**: `CircularFrameBuffer` using `collections.deque(maxlen=N)`.
*   **Clip Generation**: Retains pre-event seconds. When an alarm triggers at time $T$, pulls frames from $[T - pre, T + post]$.

---

## 4. Configuration Mappings
*   **Safety Logic**: `configs/edge/example_edge_config.yaml`
*   **Model Paths**: Defined in `detection` section.
*   **Zone Definitions**: Defined in `rules.zones` (Polygons coordinates).
