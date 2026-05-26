"""
PPE Detection Test Script
=========================

Standalone tester for the PPE detection pipeline used by the edge node
(see ``edge/app/main.py`` and ``edge/detectors/ppe_detector.py``).

It runs the PPE detector on an image or a video and writes an annotated
copy where every detection is drawn with its class label and confidence.

Two modes are supported:

* ``raw``        (default) -- draws every PPE box the model produces
                  (Hardhat, NO-Hardhat, Safety Vest, Person, ...).
* ``compliance`` -- additionally runs the person detector and the
                  ``PPEDetector.check_compliance`` logic from
                  ``main.py`` to flag COMPLIANT / VIOLATION per person.

Examples
--------
    # Annotate a single image
    python tests/ppe_detection_test.py --input data/sample.jpg

    # Annotate a video, force CPU, lower the confidence threshold
    python tests/ppe_detection_test.py --input data/4.mp4 --conf 0.35 --device cpu

    # Per-person compliance evaluation (uses the object detector too)
    python tests/ppe_detection_test.py --input data/4.mp4 --mode compliance

    # Pull model paths / device from an existing pipeline config
    python tests/ppe_detection_test.py --input data/4.mp4 \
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

from edge.detectors.ppe_detector import PPEDetector          # noqa: E402
from edge.detectors.object_detector import ObjectDetector    # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("ppe_detection_test")

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tiff"}
VIDEO_EXTS = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v"}

# BGR colours per PPE class. "NO-*" (missing PPE) is red, present PPE is green.
CLASS_COLORS = {
    "Hardhat": (0, 200, 0),
    "Mask": (0, 200, 0),
    "Safety Vest": (0, 200, 0),
    "NO-Hardhat": (0, 0, 255),
    "NO-Mask": (0, 0, 255),
    "NO-Safety Vest": (0, 0, 255),
    "Person": (255, 160, 0),
    "Safety Cone": (0, 165, 255),
    "machinery": (128, 128, 128),
    "vehicle": (200, 100, 100),
}
DEFAULT_COLOR = (180, 180, 180)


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
def annotate_raw(frame, ppe_detector):
    """Run the PPE model on the whole frame and draw every detection.

    Mirrors `PPEDetector._detect_ppe_items` as called in main.py
    (`ppe_detections = self.ppe_detector._detect_ppe_items(frame)`).
    """
    annotated = frame.copy()
    detections = ppe_detector._detect_ppe_items(frame)

    for det in detections:
        cls = det["class_name"]
        conf = det["confidence"]
        color = CLASS_COLORS.get(cls, DEFAULT_COLOR)
        draw_detection(annotated, det["bbox"], f"{cls} {conf:.2f}", color)

    draw_header(annotated, f"PPE detections: {len(detections)}")
    return annotated, len(detections)


def annotate_compliance(frame, ppe_detector, object_detector):
    """Run person detection + per-person PPE compliance evaluation.

    Mirrors the safety pipeline in `main.py._process_frame_safety`:
    persons come from the object detector, PPE items come from the PPE
    model, and `check_compliance` decides COMPLIANT / VIOLATION.
    """
    annotated = frame.copy()
    frame_size = (frame.shape[1], frame.shape[0])

    detections = object_detector.detect(frame, )
    persons = object_detector.filter_persons(detections)
    ppe_detections = ppe_detector._detect_ppe_items(frame)

    # Draw the raw PPE item boxes faintly so it is clear what was found.
    for det in ppe_detections:
        cls = det["class_name"]
        if cls in ("Person",):
            continue
        color = CLASS_COLORS.get(cls, DEFAULT_COLOR)
        draw_detection(
            annotated, det["bbox"], f"{cls} {det['confidence']:.2f}", color, 1
        )

    violations = 0
    for idx, person in enumerate(persons):
        compliance = ppe_detector.check_compliance(
            frame=frame,
            detections=ppe_detections,
            person_bbox=person["bbox"],
            zone_ids=[],
            track_id=idx,
        )
        compliant = compliance["compliant"]
        if not compliant:
            violations += 1

        color = (0, 200, 0) if compliant else (0, 0, 255)
        status = "COMPLIANT" if compliant else "VIOLATION"
        missing = compliance["violations"]
        label = f"{status} {person['confidence']:.2f}"
        if missing:
            label += "  missing: " + ", ".join(missing[:3])
        draw_detection(annotated, person["bbox"], label, color, 2)

    draw_header(
        annotated,
        f"persons: {len(persons)}  violations: {violations}  "
        f"ppe items: {len(ppe_detections)}",
    )
    return annotated, violations


# --------------------------------------------------------------------------
# Image / video runners
# --------------------------------------------------------------------------
def process_image(input_path, output_path, mode, ppe_detector, object_detector):
    frame = cv2.imread(str(input_path))
    if frame is None:
        raise ValueError(f"Could not read image: {input_path}")

    start = time.time()
    if mode == "compliance":
        annotated, _ = annotate_compliance(frame, ppe_detector, object_detector)
    else:
        annotated, _ = annotate_raw(frame, ppe_detector)
    elapsed = time.time() - start

    cv2.imwrite(str(output_path), annotated)
    logger.info("Image processed in %.3fs -> %s", elapsed, output_path)


def process_video(input_path, output_path, mode, ppe_detector, object_detector):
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
    start = time.time()
    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            frame_idx += 1

            if mode == "compliance":
                annotated, _ = annotate_compliance(
                    frame, ppe_detector, object_detector
                )
            else:
                annotated, _ = annotate_raw(frame, ppe_detector)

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
    """Pull detection model paths / device from a pipeline YAML config."""
    import yaml

    with open(config_path, "r") as f:
        cfg = yaml.safe_load(f) or {}
    detection = cfg.get("detection", {})
    return {
        "ppe_model": detection.get("ppe_model"),
        "object_model": detection.get("object_model")
        or detection.get("key_point_det_model"),
        "device": detection.get("device"),
        "confidence_threshold": detection.get("confidence_threshold"),
        "default_ppe_required": detection.get("default_ppe_required"),
    }


def parse_args():
    parser = argparse.ArgumentParser(
        description="Test PPE detection on an image or video.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--input", "-i", required=True,
        help="Path to the input image or video.",
    )
    parser.add_argument(
        "--output", "-o", default=None,
        help="Output path. Defaults to tests/output/<name>_ppe<ext>.",
    )
    parser.add_argument(
        "--mode", choices=["raw", "compliance"], default="raw",
        help="raw = draw all PPE boxes; compliance = per-person verdict.",
    )
    parser.add_argument(
        "--ppe-model", default="models/ppe_detector.pt",
        help="Path to the PPE detection model.",
    )
    parser.add_argument(
        "--object-model", default="models/yolov8n.pt",
        help="Path to the person/object model (used in compliance mode).",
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
        "--required-ppe", default="Hardhat,Safety Vest",
        help="Comma-separated required PPE class names for compliance mode. "
             "Must match the model's class names (e.g. 'Hardhat,Safety Vest').",
    )
    parser.add_argument(
        "--config", default=None,
        help="Optional pipeline YAML to source model paths/device from.",
    )
    return parser.parse_args()


def main():
    args = parse_args()

    # Optionally override model paths / device from a pipeline config.
    if args.config:
        overrides = load_config_overrides(args.config)
        if overrides.get("ppe_model"):
            args.ppe_model = overrides["ppe_model"]
        if overrides.get("object_model"):
            args.object_model = overrides["object_model"]
        if overrides.get("device"):
            args.device = overrides["device"]
        if overrides.get("confidence_threshold") is not None:
            args.conf = overrides["confidence_threshold"]
        if overrides.get("default_ppe_required"):
            args.required_ppe = ",".join(overrides["default_ppe_required"])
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
        output_path = out_dir / f"{input_path.stem}_ppe_{args.mode}{out_ext}"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Load detectors.
    required_ppe = [p.strip() for p in args.required_ppe.split(",") if p.strip()]
    logger.info("Loading PPE detector: %s (device=%s)", args.ppe_model, args.device)
    ppe_detector = PPEDetector(
        model_path=args.ppe_model,
        device=args.device,
        confidence_threshold=args.conf,
        default_required_ppe=required_ppe,
    )

    object_detector = None
    if args.mode == "compliance":
        logger.info(
            "Loading object detector: %s (device=%s)",
            args.object_model, args.device,
        )
        object_detector = ObjectDetector(
            model_path=args.object_model,
            device=args.device,
            confidence_threshold=args.conf,
        )

    logger.info("Processing %s: %s", kind, input_path)
    if kind == "image":
        process_image(
            input_path, output_path, args.mode, ppe_detector, object_detector
        )
    else:
        process_video(
            input_path, output_path, args.mode, ppe_detector, object_detector
        )

    logger.info("Done. Annotated %s written to: %s", kind, output_path)


if __name__ == "__main__":
    main()
