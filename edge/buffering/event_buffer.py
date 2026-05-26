"""
Event Buffer Module
Event buffering with video clip encoding
"""
import logging
import threading
import time
import os
import tempfile
import uuid
from typing import Optional, List, Dict, Any, Tuple
from dataclasses import dataclass, field
from queue import Queue, Empty
from pathlib import Path
import numpy as np

logger = logging.getLogger(__name__)


def _compute_iou(a: List[float], b: List[float]) -> float:
    """Compute IoU between two [x1,y1,x2,y2] boxes."""
    ix1 = max(a[0], b[0])
    iy1 = max(a[1], b[1])
    ix2 = min(a[2], b[2])
    iy2 = min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    if inter == 0.0:
        return 0.0
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0


@dataclass
class EventClip:
    """A video clip associated with an event"""
    event_id: str
    camera_id: str
    start_timestamp: float
    end_timestamp: float
    frames: List[np.ndarray] = field(default_factory=list)
    timestamps: List[float] = field(default_factory=list)
    fps: float = 15.0
    encoded_path: Optional[str] = None
    encoded_bytes: Optional[bytes] = None
    encoding: str = 'mp4'


@dataclass
class Event:
    """An event with associated metadata and media"""
    id: str
    camera_id: str
    rule_id: str
    timestamp: float
    severity: str
    track_ids: List[int]
    bboxes: List[List[float]]
    zone_id: Optional[str] = None
    details: Dict[str, Any] = field(default_factory=dict)
    snapshot: Optional[np.ndarray] = None
    snapshot_bytes: Optional[bytes] = None
    video_clip: Optional[EventClip] = None
    status: str = 'new'  # new, acknowledged, resolved, dismissed
    created_at: float = field(default_factory=time.time)
    # Per-frame bbox trajectory for the violating objects.
    # Built at create_event() time by propagating track_ids + IoU fallback across
    # every buffered frame so _annotate_frame can highlight the correct person even
    # when ByteTrack reassigns their ID across the clip window.
    # Maps frame_timestamp -> list of [x1,y1,x2,y2] boxes.
    violating_trajectory: Dict[float, List[List[float]]] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        """Convert event to dictionary for serialization"""
        return {
            'id': self.id,
            'event_id': self.id,
            'camera_id': self.camera_id,
            'rule_id': self.rule_id,
            'timestamp': self.timestamp,
            'severity': self.severity,
            'track_ids': self.track_ids,
            'bboxes': self.bboxes,
            'zone_id': self.zone_id,
            'details': self.details,
            'has_snapshot': self.snapshot is not None or self.snapshot_bytes is not None,
            'has_video_clip': self.video_clip is not None,
            'status': self.status,
            'created_at': self.created_at
        }


class VideoEncoder:
    """
    Video encoder for event clips
    Uses OpenCV for encoding
    """

    def __init__(self,
                 output_dir: str = './event_clips',
                 codec: str = 'mp4v',
                 quality: int = 23):
        """
        Initialize video encoder

        Args:
            output_dir: Directory for output files
            codec: Video codec (mp4v, avc1, etc.)
            quality: Encoding quality (lower is better)
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.codec = codec
        self.quality = quality

        logger.info(f"Video encoder initialized: output_dir={output_dir}")

    def encode_clip(self,
                   clip: EventClip,
                   output_path: Optional[str] = None) -> Optional[str]:
        """
        Encode a video clip to file

        Args:
            clip: EventClip with frames
            output_path: Output file path (auto-generated if None)

        Returns:
            Path to encoded video file, or None on failure
        """
        try:
            import cv2
        except ImportError:
            logger.error("OpenCV not available for video encoding")
            return None

        if not clip.frames:
            logger.warning("No frames to encode")
            return None

        # Generate output path if not provided
        if output_path is None:
            filename = f"{clip.event_id}_{clip.camera_id}_{int(clip.start_timestamp)}.mp4"
            output_path = str(self.output_dir / filename)

        # Get frame dimensions
        first_frame = clip.frames[0]
        h, w = first_frame.shape[:2]

        # pip-installed OpenCV bundles its own FFmpeg without libx264, so H264
        # variants always fail. Use mp4v (which works) and let the backend's
        # ffmpeg transcode to H264 when serving to browsers.
        codecs_to_try = [self.codec] + [c for c in ('mp4v', 'avc1', 'H264', 'h264') if c != self.codec]
        writer = None
        codec_used = None
        for codec in codecs_to_try:
            fourcc = cv2.VideoWriter_fourcc(*codec)
            w_candidate = cv2.VideoWriter(output_path, fourcc, clip.fps, (w, h))
            if w_candidate.isOpened():
                writer = w_candidate
                codec_used = codec
                break
            w_candidate.release()

        if writer is None:
            logger.error(f"Failed to open video writer with any codec: {output_path}")
            return None
        logger.debug(f"VideoEncoder: using codec={codec_used} for {output_path}")

        try:
            for frame in clip.frames:
                # Ensure frame is correct size
                if frame.shape[:2] != (h, w):
                    frame = cv2.resize(frame, (w, h))
                writer.write(frame)

            writer.release()
            clip.encoded_path = output_path

            logger.debug(f"Encoded {len(clip.frames)} frames to {output_path}")
            return output_path

        except Exception as e:
            logger.error(f"Error encoding video: {e}")
            writer.release()
            return None

    def encode_to_bytes(self, clip: EventClip) -> Optional[bytes]:
        """
        Encode clip to bytes (in-memory)

        Args:
            clip: EventClip with frames

        Returns:
            Encoded video bytes, or None on failure
        """
        # Encode to temp file first
        temp_path = tempfile.mktemp(suffix='.mp4')
        try:
            result_path = self.encode_clip(clip, temp_path)
            if result_path:
                with open(result_path, 'rb') as f:
                    clip.encoded_bytes = f.read()
                return clip.encoded_bytes
            return None
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

    def cleanup_old_clips(self, max_age_hours: float = 24.0):
        """Remove clips older than max_age"""
        cutoff = time.time() - (max_age_hours * 3600)
        removed = 0

        for clip_file in self.output_dir.glob('*.mp4'):
            if clip_file.stat().st_mtime < cutoff:
                clip_file.unlink()
                removed += 1

        if removed > 0:
            logger.info(f"Cleaned up {removed} old video clips")


class EventBuffer:
    """
    Buffer for events pending upload
    Handles event creation, snapshot capture, and video clip generation
    """

    def __init__(self,
                 frame_buffer,
                 video_encoder: Optional[VideoEncoder] = None,
                 pre_event_seconds: float = 5.0,
                 post_event_seconds: float = 5.0,
                 max_pending_events: int = 100,
                 enable_video_clips: bool = True):
        """
        Initialize event buffer

        Args:
            frame_buffer: Frame buffer for accessing recent frames
            video_encoder: Video encoder for clips
            pre_event_seconds: Seconds of video before event
            post_event_seconds: Seconds of video after event
            max_pending_events: Maximum events to buffer
            enable_video_clips: Whether to generate video clips
        """
        self.frame_buffer = frame_buffer
        self.video_encoder = video_encoder or VideoEncoder()
        self.pre_event_seconds = pre_event_seconds
        self.post_event_seconds = post_event_seconds
        self.max_pending_events = max_pending_events
        self.enable_video_clips = enable_video_clips

        # Called after a clip is encoded: on_clip_ready(event, clip) -> None.
        # Wired from main.py to handle disk write, MinIO upload, and URL notification.
        self.on_clip_ready = None

        # Event queues
        self._pending_events: Queue = Queue(maxsize=max_pending_events)
        self._post_capture_events: Dict[str, Tuple[Event, float]] = {}  # Events waiting for post-event frames

        # Threading
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._clip_thread: Optional[threading.Thread] = None

        logger.info(f"Event buffer initialized: pre={pre_event_seconds}s, post={post_event_seconds}s")

    def start(self):
        """start background clip generation thread"""
        self._stop_event.clear()
        self._clip_thread = threading.Thread(target=self._clip_generation_loop, daemon=True)
        self._clip_thread.start()
        logger.info("Event buffer clip generation started")

    def stop(self):
        """Stop background thread"""
        self._stop_event.set()
        if self._clip_thread:
            self._clip_thread.join(timeout=5.0)
        logger.info("Event buffer stopped")

    def create_event(self,
                    camera_id: str,
                    rule_id: str,
                    severity: str,
                    track_ids: List[int],
                    bboxes: List[List[float]],
                    zone_id: Optional[str] = None,
                    details: Optional[Dict] = None,
                    capture_clip: bool = True,
                    frame_timestamp: Optional[float] = None) -> Event:
        """
        Create a new event with snapshot

        Args:
            camera_id: Camera that generated the event
            rule_id: Rule that was violated
            severity: Event severity
            track_ids: Track IDs involved
            bboxes: Bounding boxes of objects
            zone_id: Zone where event occurred
            details: Additional event details
            capture_clip: Whether to capture video clip
            frame_timestamp: Actual capture timestamp of the triggering frame.
                             When provided, the clip window is centred on the
                             real capture time rather than the async-processing
                             time, so per-frame metadata written by
                             update_frame_metadata aligns with the clip frames.

        Returns:
            Created event
        """
        event_id = str(uuid.uuid4())
        # Use the frame's actual capture timestamp when available so the clip
        # window [timestamp-pre, timestamp+post] is centred on the frame that
        # triggered the violation, not on the later moment when the thread-pool
        # worker finished processing it.
        timestamp = frame_timestamp if frame_timestamp is not None else time.time()

        event = Event(
            id=event_id,
            camera_id=camera_id,
            rule_id=rule_id,
            timestamp=timestamp,
            severity=severity,
            track_ids=track_ids,
            bboxes=bboxes,
            zone_id=zone_id,
            details=details or {}
        )

        # Build per-frame violating trajectory while buffer is freshest
        self._build_violating_trajectory(event)

        # Capture snapshot from current frame
        self._capture_snapshot(event)

        # Schedule clip capture if enabled
        if capture_clip and self.enable_video_clips:
            # Wait for post-event frames before generating clip
            end_time = timestamp + self.post_event_seconds
            with self._lock:
                self._post_capture_events[event_id] = (event, end_time)
        else:
            # No clip needed, add to pending queue directly
            self._add_to_pending(event)

        logger.info(f"Event created: {event_id} (rule={rule_id}, severity={severity})")
        return event

    def _build_violating_trajectory(self, event: Event):
        """
        Build event.violating_trajectory: for each buffered frame in the clip window,
        find the bbox(es) belonging to the violating object(s).

        Primary match: exact track_id in event.track_ids.
        Fallback: IoU > 0.3 against last known bbox when track_id changed (occlusion /
        ID switch across frames in the ByteTrack output).

        Fire/smoke events have no track_ids; they fall straight to IoU matching against
        event.bboxes so the hazard box is still propagated correctly.
        """
        buffer = (self.frame_buffer.get_buffer(event.camera_id)
                  if hasattr(self.frame_buffer, 'get_buffer')
                  else self.frame_buffer)
        if buffer is None:
            return

        frames = buffer.get_clip_frames(
            event.timestamp, self.pre_event_seconds, self.post_event_seconds
        )
        if not frames:
            return

        violating_ids = set(event.track_ids)
        # Seed last-known positions from the violation-moment bboxes
        last_known: List[List[float]] = list(event.bboxes)

        for bf in frames:
            frame_dets = bf.metadata.get('detections', [])
            matched: List[List[float]] = []

            # Primary: exact track_id match
            for d in frame_dets:
                if d.get('track_id') in violating_ids and d.get('bbox'):
                    matched.append(d['bbox'])

            # Fallback: IoU-based proximity when no exact match found
            if not matched and last_known:
                for ref in last_known:
                    best_iou, best_bbox = 0.0, None
                    for d in frame_dets:
                        b = d.get('bbox')
                        if not b:
                            continue
                        iou = _compute_iou(ref, b)
                        if iou > best_iou and iou > 0.3:
                            best_iou, best_bbox = iou, b
                    if best_bbox:
                        matched.append(best_bbox)

            if matched:
                event.violating_trajectory[bf.timestamp] = matched
                last_known = matched

    def _capture_snapshot(self, event: Event):
        """Capture snapshot for event"""
        try:
            import cv2
        except ImportError:
            return

        buffer = self.frame_buffer.get_buffer(event.camera_id) if hasattr(self.frame_buffer, 'get_buffer') else self.frame_buffer
        if buffer is None:
            return

        latest = buffer.get_latest_frame()
        if latest is not None:
            snapshot_frame = latest.frame.copy()

            # Encode snapshot to JPEG bytes and discard the raw array
            try:
                _, encoded = cv2.imencode('.jpg', snapshot_frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
                event.snapshot_bytes = encoded.tobytes()
            except Exception as e:
                logger.warning(f"Failed to encode snapshot: {e}")
                event.snapshot = snapshot_frame  # keep raw only if encoding failed

    def _clip_generation_loop(self):
        """Background loop for generating video clips"""
        while not self._stop_event.is_set():
            try:
                current_time = time.time()
                events_to_process = []

                # Find events ready for clip generation
                with self._lock:
                    for event_id, (event, end_time) in list(self._post_capture_events.items()):
                        if current_time >= end_time:
                            events_to_process.append(event)
                            del self._post_capture_events[event_id]

                # Generate clips
                for event in events_to_process:
                    self._generate_clip(event)
                    self._add_to_pending(event)

                # Sleep briefly
                time.sleep(0.5)

            except Exception as e:
                logger.error(f"Error in clip generation loop: {e}")
                time.sleep(1.0)

    def _annotate_frame(self, buffered_frame, event: Event) -> np.ndarray:
        """Overlay event metadata on a copy of a frame using per-frame detections.

        Three-tier bbox colouring:
          - Violating object  → red thick (identified via violating_trajectory)
          - Hazard (fire/smoke) → orange thick (no track_id, always highlighted)
          - Context objects   → grey thin  (bystanders, not involved in violation)
        """
        try:
            import cv2
        except ImportError:
            return buffered_frame.frame.copy()

        out = buffered_frame.frame.copy()
        frame_ts = buffered_frame.timestamp
        frame_detections = buffered_frame.metadata.get('detections', [])
        detected_actions = event.details.get('detected_actions', [])

        # Resolve violating bboxes for this frame from the pre-built trajectory.
        # Try exact timestamp first, then nearest within 100 ms to handle sub-frame
        # rounding differences between the buffer and the trajectory dict.
        violating_bboxes = event.violating_trajectory.get(frame_ts)
        if violating_bboxes is None and event.violating_trajectory:
            closest_ts = min(event.violating_trajectory.keys(),
                             key=lambda t: abs(t - frame_ts))
            if abs(closest_ts - frame_ts) < 0.1:
                violating_bboxes = event.violating_trajectory[closest_ts]
        violating_bboxes = violating_bboxes or []
        violating_set = {tuple(map(int, b)) for b in violating_bboxes}

        action_text = None
        if detected_actions:
            action_text = (detected_actions[0] if len(detected_actions) == 1
                           else ', '.join(str(a) for a in detected_actions))

        # Draw all per-frame detections with role-based colour
        for d in frame_detections:
            bbox = d.get('bbox')
            if not bbox or len(bbox) != 4:
                continue
            x1, y1, x2, y2 = map(int, bbox)
            cls = (d.get('class_name') or '').lower()
            tid = d.get('track_id')

            if cls in ('fire', 'smoke'):
                # Orange thick — hazard, always highlighted
                color, thickness = (0, 140, 255), 2
                label = cls.upper()
            elif tuple(map(int, bbox)) in violating_set:
                # Red thick — this is the object that triggered the violation
                color, thickness = (0, 0, 255), 3
                label = f"ID:{tid} {event.rule_id}" if tid is not None else event.rule_id
            else:
                # Grey thin — bystander context
                color, thickness = (160, 160, 160), 1
                label = None

            cv2.rectangle(out, (x1, y1), (x2, y2), color, thickness)

            if label:
                (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
                by = max(y1 - 4, th + 4)
                cv2.rectangle(out, (x1, by - th - 4), (x1 + tw + 4, by), color, -1)
                cv2.putText(out, label, (x1 + 2, by - 2),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

            # Action label next to violating bbox
            if action_text and tuple(map(int, bbox)) in violating_set:
                (tw, th), _ = cv2.getTextSize(action_text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
                cv2.rectangle(out, (x1, max(0, y1 - th - 20)),
                              (x1 + tw + 4, max(0, y1 - 4)), (0, 0, 0), -1)
                cv2.putText(out, action_text, (x1 + 2, max(0, y1 - 8)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)

        # If frame has no detections at all, fall back to event.bboxes as best-effort
        if not frame_detections and event.bboxes:
            for bbox in event.bboxes:
                if bbox and len(bbox) == 4:
                    x1, y1, x2, y2 = map(int, bbox)
                    # cv2.rectangle(out, (x1, y1), (x2, y2), (0, 0, 255), 2)

        # Top-left overlay: action / rule / severity
        lines = []
        if detected_actions:
            lines.append(f"Action: {', '.join(str(a) for a in detected_actions)}")
        lines.append(f"Rule: {event.rule_id}")
        lines.append(f"Severity: {event.severity.upper()}")

        y = 30
        for line in lines:
            (tw, th), _ = cv2.getTextSize(line, cv2.FONT_HERSHEY_SIMPLEX, 0.65, 2)
            cv2.rectangle(out, (8, y - th - 4), (14 + tw, y + 4), (0, 0, 0), -1)
            cv2.putText(out, line, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 0, 255), 2)
            y += th + 10

        return out

    def _generate_clip(self, event: Event):
        """Generate video clip for event"""
        buffer = self.frame_buffer.get_buffer(event.camera_id) if hasattr(self.frame_buffer, 'get_buffer') else self.frame_buffer
        if buffer is None:
            logger.warning(f"No buffer found for camera {event.camera_id}, cannot generate clip for event {event.id}")
            return

        # Log buffer state before fetching
        buf_size = len(buffer) if hasattr(buffer, '__len__') else '?'
        buf_oldest = getattr(buffer, 'oldest_timestamp', None)
        buf_newest = getattr(buffer, 'newest_timestamp', None)
        logger.info(
            f"[CLIP] Event {event.id}: buffer has {buf_size} frames, "
            f"range=[{buf_oldest:.3f}, {buf_newest:.3f}] event_ts={event.timestamp:.3f} "
            f"requesting [{event.timestamp - self.pre_event_seconds:.3f}, "
            f"{event.timestamp + self.post_event_seconds:.3f}] "
            f"(pre={self.pre_event_seconds}s, post={self.post_event_seconds}s)"
        )

        # Get frames for clip
        frames = buffer.get_clip_frames(
            event.timestamp,
            self.pre_event_seconds,
            self.post_event_seconds
        )

        if not frames:
            logger.warning(
                f"[CLIP] No frames returned for event {event.id} — "
                f"buffer range [{buf_oldest}, {buf_newest}] does not overlap "
                f"[{event.timestamp - self.pre_event_seconds}, {event.timestamp + self.post_event_seconds}]"
            )
            return

        # Diagnostic: log pre/post split and timestamp span
        pre_frames = [f for f in frames if f.timestamp < event.timestamp]
        post_frames = [f for f in frames if f.timestamp >= event.timestamp]
        duration = frames[-1].timestamp - frames[0].timestamp
        logger.info(
            f"[CLIP] Event {event.id}: {len(frames)} frames total "
            f"(pre={len(pre_frames)}, post={len(post_frames)}) "
            f"span={duration:.3f}s "
            f"ts_range=[{frames[0].timestamp:.3f}, {frames[-1].timestamp:.3f}]"
        )

        # Annotate each frame with event metadata (action type, rule, severity, bboxes).
        # Pass the full BufferedFrame so per-frame detection bboxes are used when available.
        annotated_frames = [self._annotate_frame(f, event) for f in frames]

        # Calculate FPS from actual frame timestamps.
        # Fallback to target_fps when duration is too short to be meaningful
        # (avoids absurdly high FPS that makes the video look like a single frame).
        target_fps = getattr(buffer, 'target_fps', 15.0)
        if duration >= 0.5:
            fps = len(frames) / duration
        else:
            fps = target_fps
            logger.warning(
                f"[CLIP] Event {event.id}: frame duration {duration:.3f}s is too short "
                f"to compute reliable FPS — using target_fps={target_fps:.1f}. "
                f"This usually means only {len(frames)} frame(s) were retrieved."
            )

        logger.info(f"[CLIP] Event {event.id}: computed fps={fps:.2f} (duration={duration:.3f}s, frames={len(frames)})")

        # Create clip
        clip = EventClip(
            event_id=event.id,
            camera_id=event.camera_id,
            start_timestamp=frames[0].timestamp,
            end_timestamp=frames[-1].timestamp,
            frames=annotated_frames,
            timestamps=[f.timestamp for f in frames],
            fps=fps
        )

        # Encode clip
        self.video_encoder.encode_to_bytes(clip)
        # Free the annotated frame copies — encoded bytes are all that's needed downstream
        clip.frames.clear()
        event.video_clip = clip

        logger.info(f"[CLIP] Generated clip for event {event.id}: {len(frames)} frames at {fps:.2f}fps ({duration:.2f}s)")

        # Notify caller (e.g. main.py) so it can write to disk, upload to MinIO,
        # and register the clip URL with the backend.
        if self.on_clip_ready is not None and clip.encoded_bytes:
            try:
                self.on_clip_ready(event, clip)
            except Exception as e:
                logger.error(f"[CLIP] on_clip_ready callback raised for event {event.id}: {e}")

    def drain_camera(self, camera_id: str):
        """Force-generate clips for all pending events of a camera synchronously.

        Called by the pipeline before a camera's frame buffer is deleted so that
        events still waiting in _post_capture_events (for their post_event_seconds
        window to expire) are encoded while the buffer still exists.
        Must be called BEFORE frame_buffer.remove_camera(camera_id).
        """
        with self._lock:
            event_ids = [eid for eid, (ev, _) in self._post_capture_events.items()
                         if ev.camera_id == camera_id]
            events = [self._post_capture_events.pop(eid)[0] for eid in event_ids]

        if not events:
            return

        logger.info(f"[DRAIN] Force-generating {len(events)} pending clip(s) for camera {camera_id}")
        for event in events:
            self._generate_clip(event)
            self._add_to_pending(event)

    def _add_to_pending(self, event: Event):
        """Add event to pending queue"""
        try:
            self._pending_events.put_nowait(event)
        except:
            logger.warning(f"Pending event queue full, dropping event: {event.id}")

    def get_pending_events(self, max_count: int = 10) -> List[Event]:
        """
        Get pending events for upload

        Args:
            max_count: Maximum events to return

        Returns:
            List of pending events
        """
        events = []
        while len(events) < max_count:
            try:
                event = self._pending_events.get_nowait()
                events.append(event)
            except Empty:
                break
        return events

    def get_pending_count(self) -> int:
        """Get count of pending events"""
        return self._pending_events.qsize()

    def get_stats(self) -> Dict:
        """Get buffer statistics"""
        with self._lock:
            return {
                'pending_events': self._pending_events.qsize(),
                'max_pending': self.max_pending_events,
                'awaiting_post_capture': len(self._post_capture_events),
                'pre_event_seconds': self.pre_event_seconds,
                'post_event_seconds': self.post_event_seconds,
                'video_clips_enabled': self.enable_video_clips
            }
