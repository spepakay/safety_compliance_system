# Detection Tests

Standalone testers for the detection pipelines used by the edge node
(`edge/app/main.py`, `edge/detectors/`).

Each script takes an **image or video** as input and writes an annotated
**image or video** where every detection is drawn with a bounding box,
class label and confidence score.

## Scripts

| Script | Detector tested | Source modules |
|--------|-----------------|----------------|
| `ppe_detection_test.py` | PPE compliance | `edge/detectors/ppe_detector.py`, `object_detector.py` |
| `smoke_fire_detection_test.py` | Smoke / fire hazards | `edge/detectors/smoke_fire_detector.py` |
| `action_recognition_test.py` | Human action recognition | `edge/detectors/action_recognition_detector.py`, `object_detector.py` |
| `run_ppe_tests.sh` | Convenience wrapper for the PPE tester | — |

## Requirements

The repo's normal runtime dependencies (`ultralytics`, `opencv-python`,
`numpy`, `pyyaml`). They are already installed in the project `.venv`.

Run every command from the **repository root** so the model paths resolve.
Outputs go to `tests/output/` by default (git-ignored).

---

## 1. PPE detection — `ppe_detection_test.py`

```bash
# Annotate a single image (raw mode -- draws all PPE boxes)
python tests/ppe_detection_test.py --input data/sample.jpg

# Annotate a video, lower the confidence threshold, force CPU
python tests/ppe_detection_test.py --input data/4.mp4 --conf 0.35 --device cpu

# Per-person compliance evaluation (also loads the person detector)
python tests/ppe_detection_test.py --input data/4.mp4 --mode compliance

# Source model paths / device from an existing pipeline config
python tests/ppe_detection_test.py --input data/4.mp4 \
    --config config_Default_Safety_Compliance.yaml
```

### Modes

- **`raw`** — calls `PPEDetector._detect_ppe_items(frame)` on the whole
  frame (as `main.py._process_frame_safety` does) and draws every
  detection: `Hardhat`, `Mask`, `Safety Vest`, `NO-Hardhat`, `NO-Mask`,
  `NO-Safety Vest`, `Person`, `Safety Cone`, `machinery`, `vehicle`.
  Present PPE is drawn green, missing PPE (`NO-*`) red.
- **`compliance`** — additionally runs the object detector for persons and
  calls `PPEDetector.check_compliance(...)` per person, drawing a green
  `COMPLIANT` or red `VIOLATION` box with the list of missing items.

### Options

| Flag | Default | Description |
|------|---------|-------------|
| `--input`, `-i` | *(required)* | Input image or video path. |
| `--output`, `-o` | `tests/output/<name>_ppe_<mode><ext>` | Output path. |
| `--mode` | `raw` | `raw` or `compliance`. |
| `--ppe-model` | `models/ppe_detector.pt` | PPE detection model. |
| `--object-model` | `models/yolov8n.pt` | Person detector (compliance mode only). |
| `--device` | `cpu` | `cpu` or `cuda`. |
| `--conf` | `0.5` | Confidence threshold. |
| `--required-ppe` | `Hardhat,Safety Vest` | Required PPE class names for compliance mode (must match the model's class names). |
| `--config` | *(none)* | Optional pipeline YAML; overrides model paths / device / threshold. |

> **Note:** the `PPEDetector` default required-PPE list is lowercase
> (`hardhat, vest, ...`) and never matches the model's class names
> (`Hardhat`, `Safety Vest`), so compliance would always report a
> violation. Use `--required-ppe` to supply names that match the model.

---

## 2. Smoke & fire detection — `smoke_fire_detection_test.py`

```bash
# Annotate a single image (raw per-frame detections)
python tests/smoke_fire_detection_test.py --input data/fire.jpg

# Annotate a video with the production temporal pipeline
python tests/smoke_fire_detection_test.py --input data/fire.mp4 --mode temporal

# Lower the confidence threshold, force CPU
python tests/smoke_fire_detection_test.py --input data/fire.mp4 --conf 0.2 --device cpu

# Source model path / device from an existing pipeline config
python tests/smoke_fire_detection_test.py --input data/fire.mp4 \
    --config config_Default_Safety_Compliance.yaml
```

### Modes

- **`raw`** (default) — per-frame model output via
  `SmokeFireDetector._detect_single_frame`. Un-filtered, so it produces
  boxes even for a single still image.
- **`temporal`** — the full `SmokeFireDetector.detect` pipeline exactly as
  `main.py._process_frame_safety` calls it. Multi-frame temporal filtering
  suppresses false positives (steam, reflections), and detections are
  drawn with a severity tag (`critical` / `high` / `medium` / `low`) and a
  temporal-consistency score `T:`.

> **Note:** temporal mode needs several consecutive frames to build
> consistency, so on a **single image** it usually yields nothing. Use a
> video, or pass `--temporal-threshold 0` for stills.

### Options

| Flag | Default | Description |
|------|---------|-------------|
| `--input`, `-i` | *(required)* | Input image or video path. |
| `--output`, `-o` | `tests/output/<name>_smokefire_<mode><ext>` | Output path. |
| `--mode` | `raw` | `raw` or `temporal`. |
| `--model` | `models/smoke_fire.pt` | Smoke/fire detection model. |
| `--device` | `cpu` | `cpu` or `cuda`. |
| `--conf` | `0.3` | Confidence threshold. |
| `--temporal-window` | `10` | Frames used for temporal analysis. |
| `--temporal-threshold` | `0.3` | Required temporal consistency 0-1 (temporal mode). Set `0` for stills. |
| `--config` | *(none)* | Optional pipeline YAML; overrides model path / device / window. |

Hazard classes: `fire` (red), `smoke` (gray), `spark` (orange).

---

## 3. Action recognition — `action_recognition_test.py`

Runs the same two-stage pipeline as `main.py._process_frame_safety`:

1. **Person detection** — `ObjectDetector` with `models/yolov8n.pt`
   produces person boxes.
2. **Action recognition** — `ActionRecognitionDetector.detect(frame,
   detections)` crops each person and classifies the action with a SigLIP
   image classifier (`prithivMLmods/Human-Action-Recognition`).

```bash
# Annotate a single image
python tests/action_recognition_test.py --input data/sample.jpg

# Annotate a video, lower the action-confidence threshold
python tests/action_recognition_test.py --input data/4.mp4 --action-conf 0.3

# Source the person-model path / device from an existing pipeline config
python tests/action_recognition_test.py --input data/4.mp4 \
    --config config_Default_Safety_Compliance.yaml
```

Each person is drawn with its bounding box and predicted action +
confidence. Hazardous actions (`falling`, `fighting`, `running`) are red,
other actions green, and persons with no confident action prediction are
gray (`person <conf>`). Recognised action classes: `calling`, `clapping`,
`cycling`, `dancing`, `drinking`, `eating`, `fighting`→`falling`,
`hugging`, `laughing`, `listening_to_music`, `running`, `sitting`,
`sleeping`, `texting`, `using_laptop`.

### Options

| Flag | Default | Description |
|------|---------|-------------|
| `--input`, `-i` | *(required)* | Input image or video path. |
| `--output`, `-o` | `tests/output/<name>_action<ext>` | Output path. |
| `--object-model` | `models/yolov8n.pt` | Person detection model. |
| `--action-model` | `prithivMLmods/Human-Action-Recognition` | SigLIP action model (HF id or path). |
| `--device` | `cpu` | `cpu` or `cuda` (person detector). |
| `--conf` | `0.5` | Confidence threshold for person detection. |
| `--action-conf` | `0.5` | Confidence threshold for accepting an action prediction. |
| `--config` | *(none)* | Optional pipeline YAML; overrides person-model path / device. |

> **Note:** the SigLIP action model is downloaded from HuggingFace on
> first run (cached afterwards), so the first invocation needs network
> access. `transformers` and `torch` must be installed.

---

## Output

Annotated files are written to `tests/output/` by default. The header
banner in the top-left corner shows per-frame counts (detections,
persons, violations, alerts).
