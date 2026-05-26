"""
Action Recognition Test Script
==============================

Standalone tester for the action-recognition pipeline used by the edge
node (see ``edge/app/main.py`` and
``edge/detectors/action_recognition_detector.py``).

The pipeline has two stages, exactly as ``main.py._process_frame_safety``
runs them:

1. **Person detection** -- ``ObjectDetector`` with ``models/yolov8n.pt``
   (the same model wired up in ``main.py``) produces person boxes.
2. **Action recognition** -- ``ActionRecognitionDetector.detect(frame,
   detections)`` crops each person and classifies the action with a
   SigLIP image classifier, writing ``action_label`` / ``action_confidence``
   back onto the detection dicts.

The script runs both stages on an image or a video and writes an
annotated copy where every person is drawn with its bounding box, the
predicted action and the confidence score.

Examples
--------
    # Annotate a single image
    python tests/action_recognition_test.py --input data/sample.jpg

    # Annotate a video, lower the action-confidence threshold
    python tests/action_recognition_test.py --input data/4.mp4 --action-conf 0.3

    # Force CPU and a different person model
    python tests/action_recognition_test.py --input data/4.mp4 --device cpu

    # Pull the person-model path / device from an existing pipeline config
    python tests/action_recognition_test.py --input data/4.mp4 \
        --config config_Default_Safety_Compliance.yaml
"""
import argparse
import logging
import sys
import time
from pathlib import Path

import cv2

# --- Make the repo root importable -----------------------------------------
# This file lives in <root>/tests/, the detector modules expect <root> on the
# path (they do `from profiling_utils import profile`, `from edge...`).
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from edge.detectors.object_detector import ObjectDetector                # noqa: E402
from edge.detectors.action_recognition_detector import ActionRecognitionDetector  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("action_recognition_test")

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tiff"}
VIDEO_EXTS = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v"}

# BGR colours. Actions the safety pipeline treats as hazardous are red,
# everything else green; persons with no action prediction are gray.
ALERT_ACTIONS = {"falling", "fighting", "running"}
COLOR_ALERT = (0, 0, 255)
COLOR_OK = (0, 200, 0)
COLOR_NO_ACTION = (160, 160, 160)


# --------------------------------------------------------------------------
# Drawing helpers
# --------------------------------------------------------------------------
def draw_detection(frame, bbox, label, color, thickness=2):
    """Draw one bounding box with a filled label tag above it."""
    x1, y1, x2, y2 = (int(round(v)) for v in bbox)
    cv2.rectangle(frame, (x1, y1), (x2, y2), color, thickness)

    (tw, th), baseline = cv2.getTextSize(
        label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1
    )
    # Keep the label tag inside the frame.
    tag_top = max(0, y1 - th - baseline - 4)
    cv2.rectangle(
        frame,
        (x1, tag_top),
        (x1 + tw + 4, tag_top + th + baseline + 4),
        color,
        -1,
    )
    cv2.putText(
        frame,
        label,
        (x1 + 2, tag_top + th + 2),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5,
        (255, 255, 255),
        1,
        cv2.LINE_AA,
    )
    return frame


def draw_header(frame, text):
    """Draw a small summary banner in the top-left corner."""
    (tw, th), baseline = cv2.getTextSize(
        text, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2
    )
    cv2.rectangle(frame, (0, 0), (tw + 14, th + baseline + 12), (0, 0, 0), -1)
    cv2.putText(
        frame,
        text,
        (7, th + 6),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (255, 255, 255),
        2,
        cv2.LINE_AA,
    )
    return frame


# --------------------------------------------------------------------------
# Detection logic
# --------------------------------------------------------------------------
def annotate(frame, object_detector, action_detector):
    """Run person detection + action recognition and draw the result.

    Mirrors `main.py._process_frame_safety`:
        detections = self.object_detector.detect(frame)
        action_rec_info = self.action_recognition.detect(frame, detections)
    """
    annotated = frame.copy()

    # Stage 1: person detection with models/yolov8n.pt.
    detections = object_detector.detect(frame)
    persons = object_detector.filter_persons(detections)

    # Stage 2: action recognition. detect() mutates the dicts in place,
    # adding action_label / action_confidence for confident predictions.
    action_detector.detect(frame, persons)

    actioned = 0
    for person in persons:
        label = person.get("action_label")
        conf = person.get("action_confidence")

        if label is None:
            # Person detected but no confident action prediction.
            text = f"person {person['confidence']:.2f}"
            color = COLOR_NO_ACTION
        else:
            actioned += 1
            text = f"{label} {conf:.2f}"
            color = COLOR_ALERT if label in ALERT_ACTIONS else COLOR_OK

        draw_detection(annotated, person["bbox"], text, color)

    draw_header(
        annotated,
        f"persons: {len(persons)}  actions recognised: {actioned}",
    )
    return annotated, len(persons), actioned


# --------------------------------------------------------------------------
# Image / video runners
# --------------------------------------------------------------------------
def process_image(input_path, output_path, object_detector, action_detector):
    frame = cv2.imread(str(input_path))
    if frame is None:
        raise ValueError(f"Could not read image: {input_path}")

    start = time.time()
    annotated, persons, actioned = annotate(
        frame, object_detector, action_detector
    )
    elapsed = time.time() - start

    cv2.imwrite(str(output_path), annotated)
    logger.info(
        "Image processed in %.3fs (%d persons, %d actions) -> %s",
        elapsed, persons, actioned, output_path,
    )


def process_video(input_path, output_path, object_detector, action_detector):
    cap = cv2.VideoCapture(str(input_path))
    if not cap.isOpened():
        raise ValueError(f"Could not open video: {input_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0

    writer = cv2.VideoWriter(
        str(output_path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        fps,
        (width, height),
    )
    if not writer.isOpened():
        cap.release()
        raise RuntimeError(f"Could not open video writer for {output_path}")

    logger.info(
        "Video: %dx%d @ %.2f fps, %s frames",
        width, height, fps, total or "?",
    )

    frame_idx = 0
    start = time.time()
    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            frame_idx += 1

            annotated, _, _ = annotate(frame, object_detector, action_detector)
            writer.write(annotated)

            if frame_idx % 25 == 0:
                done = f"{frame_idx}/{total}" if total else str(frame_idx)
                logger.info("Processed %s frames", done)
    finally:
        cap.release()
        writer.release()

    elapsed = time.time() - start
    avg_fps = frame_idx / elapsed if elapsed > 0 else 0.0
    logger.info(
        "Video done: %d frames in %.1fs (%.1f fps) -> %s",
        frame_idx, elapsed, avg_fps, output_path,
    )


# --------------------------------------------------------------------------
# Config / CLI
# --------------------------------------------------------------------------
def load_config_overrides(config_path):
    """Pull the person-model path / device from a pipeline YAML config."""
    import yaml

    with open(config_path, "r") as f:
        cfg = yaml.safe_load(f) or {}
    detection = cfg.get("detection", {})
    return {
        # main.py builds the object detector from key_point_det_model.
        "object_model": detection.get("object_model")
        or detection.get("key_point_det_model"),
        "device": detection.get("device"),
        "confidence_threshold": detection.get("confidence_threshold"),
    }


def parse_args():
    parser = argparse.ArgumentParser(
        description="Test action recognition on an image or video.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--input", "-i", required=True,
        help="Path to the input image or video.",
    )
    parser.add_argument(
        "--output", "-o", default=None,
        help="Output path. Defaults to tests/output/<name>_action<ext>.",
    )
    parser.add_argument(
        "--object-model", default="models/yolov8n.pt",
        help="Path to the person detection model.",
    )
    parser.add_argument(
        "--action-model", default="prithivMLmods/Human-Action-Recognition",
        help="SigLIP action-recognition model (HuggingFace id or path).",
    )
    parser.add_argument(
        "--device", default="cpu", choices=["cpu", "cuda"],
        help="Inference device for the person detector.",
    )
    parser.add_argument(
        "--conf", type=float, default=0.5,
        help="Confidence threshold for person detection.",
    )
    parser.add_argument(
        "--action-conf", type=float, default=0.6,
        help="Confidence threshold for accepting an action prediction.",
    )
    parser.add_argument(
        "--config", default=None,
        help="Optional pipeline YAML to source the person-model / device from.",
    )
    return parser.parse_args()


def main():
    args = parse_args()

    # Optionally override the person model / device from a pipeline config.
    if args.config:
        overrides = load_config_overrides(args.config)
        if overrides.get("object_model"):
            args.object_model = overrides["object_model"]
        if overrides.get("device"):
            args.device = overrides["device"]
        if overrides.get("confidence_threshold") is not None:
            args.conf = overrides["confidence_threshold"]
        logger.info("Applied overrides from config: %s", args.config)

    input_path = Path(args.input)
    if not input_path.exists():
        raise FileNotFoundError(f"Input not found: {input_path}")

    ext = input_path.suffix.lower()
    if ext in IMAGE_EXTS:
        kind = "image"
    elif ext in VIDEO_EXTS:
        kind = "video"
    else:
        raise ValueError(
            f"Unsupported input extension '{ext}'. "
            f"Images: {sorted(IMAGE_EXTS)}; videos: {sorted(VIDEO_EXTS)}"
        )

    # Resolve the output path.
    if args.output:
        output_path = Path(args.output)
    else:
        out_dir = PROJECT_ROOT / "tests" / "output"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_ext = ext if kind == "image" else ".mp4"
        output_path = out_dir / f"{input_path.stem}_action{out_ext}"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Stage 1: person detector (models/yolov8n.pt, same as main.py).
    logger.info(
        "Loading person detector: %s (device=%s)",
        args.object_model, args.device,
    )
    object_detector = ObjectDetector(
        model_path=args.object_model,
        device=args.device,
        confidence_threshold=args.conf,
    )

    # Stage 2: action recognition (SigLIP classifier).
    logger.info("Loading action recognition model: %s", args.action_model)
    action_detector = ActionRecognitionDetector(
        model_path=args.action_model,
        confidence_threshold=args.action_conf,
    )

    logger.info("Processing %s: %s", kind, input_path)
    if kind == "image":
        process_image(input_path, output_path, object_detector, action_detector)
    else:
        process_video(input_path, output_path, object_detector, action_detector)

    logger.info("Done. Annotated %s written to: %s", kind, output_path)


if __name__ == "__main__":
    main()
