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

    def to_dict(self) -> Dict:
        """Convert event to dictionary for serialization"""
        return {
            'id': self.id,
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
                 output_dir: str = '/tmp/event_clips',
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

        # Create video writer
        fourcc = cv2.VideoWriter_fourcc(*self.codec)
        writer = cv2.VideoWriter(output_path, fourcc, clip.fps, (w, h))

        if not writer.isOpened():
            logger.error(f"Failed to open video writer: {output_path}")
            return None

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

        # Event queues
        self._pending_events: Queue = Queue(maxsize=max_pending_events)
        self._post_capture_events: Dict[str, Tuple[Event, float]] = {}  # Events waiting for post-event frames

        # Threading
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._clip_thread: Optional[threading.Thread] = None

        logger.info(f"Event buffer initialized: pre={pre_event_seconds}s, post={post_event_seconds}s")

    def start(self):
        """Start background clip generation thread"""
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
                    capture_clip: bool = True) -> Event:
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

        Returns:
            Created event
        """
        event_id = str(uuid.uuid4())
        timestamp = time.time()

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
            event.snapshot = latest.frame.copy()

            # Encode snapshot to JPEG bytes
            try:
                _, encoded = cv2.imencode('.jpg', event.snapshot, [cv2.IMWRITE_JPEG_QUALITY, 85])
                event.snapshot_bytes = encoded.tobytes()
            except Exception as e:
                logger.warning(f"Failed to encode snapshot: {e}")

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

    def _generate_clip(self, event: Event):
        """Generate video clip for event"""
        buffer = self.frame_buffer.get_buffer(event.camera_id) if hasattr(self.frame_buffer, 'get_buffer') else self.frame_buffer
        if buffer is None:
            return

        # Get frames for clip
        frames = buffer.get_clip_frames(
            event.timestamp,
            self.pre_event_seconds,
            self.post_event_seconds
        )

        if not frames:
            logger.warning(f"No frames available for clip: {event.id}")
            return

        # Create clip
        clip = EventClip(
            event_id=event.id,
            camera_id=event.camera_id,
            start_timestamp=frames[0].timestamp,
            end_timestamp=frames[-1].timestamp,
            frames=[f.frame for f in frames],
            timestamps=[f.timestamp for f in frames],
            fps=len(frames) / max(0.1, frames[-1].timestamp - frames[0].timestamp)
        )

        # Encode clip
        self.video_encoder.encode_to_bytes(clip)
        event.video_clip = clip

        logger.debug(f"Generated clip for event {event.id}: {len(frames)} frames")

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
