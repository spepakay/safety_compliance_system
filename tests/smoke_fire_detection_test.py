"""
Smoke & Fire Detection Test Script
==================================

Standalone tester for the smoke/fire detection pipeline used by the edge
node (see ``edge/app/main.py`` and ``edge/detectors/smoke_fire_detector.py``).

It runs the smoke/fire detector on an image or a video and writes an
annotated copy where every detection is drawn with its hazard label,
confidence and (in temporal mode) severity.

Two modes are supported:

* ``raw``       (default) -- per-frame model output via
                 ``SmokeFireDetector._detect_single_frame``. Works for a
                 single image and shows every box the model produces.
* ``temporal``  -- the full ``SmokeFireDetector.detect`` pipeline exactly
                 as ``main.py._process_frame_safety`` calls it. Multi-frame
                 temporal filtering suppresses false positives, so this is
                 meaningful for videos (a single image yields nothing
                 unless ``--temporal-threshold 0`` is passed).

Examples
--------
    # Annotate a single image (raw per-frame detections)
    python tests/smoke_fire_detection_test.py --input data/fire.jpg

    # Annotate a video with the production temporal pipeline
    python tests/smoke_fire_detection_test.py --input data/fire.mp4 --mode temporal

    # Lower the confidence threshold, force CPU
    python tests/smoke_fire_detection_test.py --input data/fire.mp4 --conf 0.2 --device cpu

    # Pull model paths / device from an existing pipeline config
    python tests/smoke_fire_detection_test.py --input data/fire.mp4 \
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

from edge.detectors.smoke_fire_detector import SmokeFireDetector  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("smoke_fire_detection_test")

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tiff"}
VIDEO_EXTS = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v"}

# BGR colours per hazard class.
CLASS_COLORS = {
    "fire": (0, 0, 255),       # Red
    "flame": (0, 0, 255),      # Red
    "smoke": (160, 160, 160),  # Gray
    "spark": (0, 165, 255),    # Orange
}
DEFAULT_COLOR = (0, 0, 255)

# Severity -> extra outline thickness for emphasis.
SEVERITY_EMPHASIS = {"critical": 4, "high": 2, "medium": 0, "low": 0}


# --------------------------------------------------------------------------
# Drawing helpers
# --------------------------------------------------------------------------
def draw_detection(frame, bbox, label, color, thickness=2, emphasis=0):
    """Draw one bounding box with a filled label tag above it."""
    x1, y1, x2, y2 = (int(round(v)) for v in bbox)
    cv2.rectangle(frame, (x1, y1), (x2, y2), color, thickness)

    # An extra outline for high-severity hazards.
    if emphasis:
        cv2.rectangle(
            frame,
            (x1 - emphasis, y1 - emphasis),
            (x2 + emphasis, y2 + emphasis),
            color,
            1,
        )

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
def _hazard_name(det):
    """Hazard class name works for both raw dets and temporal alerts."""
    return det.get("class_name") or det.get("type") or det.get("label") or "fire"


def annotate_raw(frame, detector):
    """Draw raw per-frame model output.

    Uses `SmokeFireDetector._detect_single_frame`, the un-filtered detector
    output, so it produces boxes even for a single still image.
    """
    annotated = frame.copy()
    detections = detector._detect_single_frame(frame)

    drawn = 0
    for det in detections:
        if det["confidence"] < detector.confidence_threshold:
            continue
        drawn += 1
        cls = _hazard_name(det)
        color = CLASS_COLORS.get(cls.lower(), DEFAULT_COLOR)
        label = f"{cls.upper()} {det['confidence']:.2f}"
        draw_detection(annotated, det["bbox"], label, color)

    draw_header(annotated, f"raw smoke/fire detections: {drawn}")
    return annotated, drawn


def annotate_temporal(frame, detector):
    """Draw the temporally-filtered alerts.

    Uses `SmokeFireDetector.detect`, exactly as `main.py` calls it
    (`smoke_fire_alerts = self.smoke_fire_detector.detect(frame)`). The
    detector keeps multi-frame state, so call it once per frame in order.
    """
    annotated = frame.copy()
    alerts = detector.detect(frame)

    for alert in alerts:
        cls = _hazard_name(alert)
        color = CLASS_COLORS.get(cls.lower(), DEFAULT_COLOR)
        severity = alert.get("severity", "medium")
        emphasis = SEVERITY_EMPHASIS.get(severity, 0)
        label = f"{cls.upper()} {alert['confidence']:.2f} [{severity}]"
        tcon = alert.get("temporal_consistency")
        if tcon is not None:
            label += f" T:{tcon:.2f}"
        draw_detection(annotated, alert["bbox"], label, color, 2, emphasis)

    draw_header(annotated, f"smoke/fire alerts: {len(alerts)}")
    return annotated, len(alerts)


# --------------------------------------------------------------------------
# Image / video runners
# --------------------------------------------------------------------------
def process_image(input_path, output_path, mode, detector):
    frame = cv2.imread(str(input_path))
    if frame is None:
        raise ValueError(f"Could not read image: {input_path}")

    start = time.time()
    if mode == "temporal":
        annotated, count = annotate_temporal(frame, detector)
        if count == 0:
            logger.warning(
                "Temporal mode produced no alerts on a single image. "
                "Temporal filtering needs several consecutive frames - "
                "use a video, or pass --temporal-threshold 0 for stills."
            )
    else:
        annotated, _ = annotate_raw(frame, detector)
    elapsed = time.time() - start

    cv2.imwrite(str(output_path), annotated)
    logger.info("Image processed in %.3fs -> %s", elapsed, output_path)


def process_video(input_path, output_path, mode, detector):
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
        "Video: %dx%d @ %.2f fps, %s frames, mode=%s",
        width, height, fps, total or "?", mode,
    )

    frame_idx = 0
    alert_frames = 0
    start = time.time()
    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            frame_idx += 1

            if mode == "temporal":
                annotated, count = annotate_temporal(frame, detector)
            else:
                annotated, count = annotate_raw(frame, detector)
            if count:
                alert_frames += 1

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
        "Video done: %d frames in %.1fs (%.1f fps), %d frames with "
        "detections -> %s",
        frame_idx, elapsed, avg_fps, alert_frames, output_path,
    )


# --------------------------------------------------------------------------
# Config / CLI
# --------------------------------------------------------------------------
def load_config_overrides(config_path):
    """Pull detection model path / device / window from a pipeline YAML."""
    import yaml

    with open(config_path, "r") as f:
        cfg = yaml.safe_load(f) or {}
    detection = cfg.get("detection", {})
    return {
        "smoke_fire_model": detection.get("smoke_fire_model"),
        "device": detection.get("device"),
        "temporal_window": detection.get("temporal_window"),
    }


def parse_args():
    parser = argparse.ArgumentParser(
        description="Test smoke/fire detection on an image or video.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--input", "-i", required=True,
        help="Path to the input image or video.",
    )
    parser.add_argument(
        "--output", "-o", default=None,
        help="Output path. Defaults to tests/output/<name>_smokefire<ext>.",
    )
    parser.add_argument(
        "--mode", choices=["raw", "temporal"], default="raw",
        help="raw = per-frame model output; temporal = main.py's "
             "multi-frame filtered pipeline.",
    )
    parser.add_argument(
        "--model", default="models/smoke_fire.pt",
        help="Path to the smoke/fire detection model.",
    )
    parser.add_argument(
        "--device", default="cpu", choices=["cpu", "cuda"],
        help="Inference device.",
    )
    parser.add_argument(
        "--conf", type=float, default=0.7,
        help="Confidence threshold for detections.",
    )
    parser.add_argument(
        "--temporal-window", type=int, default=10,
        help="Number of frames used for temporal analysis.",
    )
    parser.add_argument(
        "--temporal-threshold", type=float, default=0.3,
        help="Required temporal consistency 0-1 (temporal mode). "
             "Set to 0 to allow single-frame/still detections.",
    )
    parser.add_argument(
        "--config", default=None,
        help="Optional pipeline YAML to source model path/device from.",
    )
    return parser.parse_args()


def main():
    args = parse_args()

    # Optionally override model path / device / window from a pipeline config.
    if args.config:
        overrides = load_config_overrides(args.config)
        if overrides.get("smoke_fire_model"):
            args.model = overrides["smoke_fire_model"]
        if overrides.get("device"):
            args.device = overrides["device"]
        if overrides.get("temporal_window"):
            args.temporal_window = overrides["temporal_window"]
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
        output_path = out_dir / f"{input_path.stem}_smokefire_{args.mode}{out_ext}"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Load the detector.
    logger.info(
        "Loading smoke/fire detector: %s (device=%s)", args.model, args.device
    )
    detector = SmokeFireDetector(
        model_path=args.model,
        device=args.device,
        temporal_window=args.temporal_window,
        confidence_threshold=args.conf,
        temporal_threshold=args.temporal_threshold,
    )

    logger.info("Processing %s: %s (mode=%s)", kind, input_path, args.mode)
    if kind == "image":
        process_image(input_path, output_path, args.mode, detector)
    else:
        process_video(input_path, output_path, args.mode, detector)

    logger.info("Done. Annotated %s written to: %s", kind, output_path)


if __name__ == "__main__":
    main()
