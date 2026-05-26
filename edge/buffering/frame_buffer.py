"""
Frame Buffer Module
Circular frame buffer for video clip generation
"""
import logging
import threading
import time
from typing import Optional, List, Tuple, Dict, Any
from collections import deque
from dataclasses import dataclass, field
import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class BufferedFrame:
    """A buffered frame with metadata"""
    frame: np.ndarray
    timestamp: float
    frame_id: int
    camera_id: str
    metadata: Dict[str, Any] = field(default_factory=dict)


class CircularFrameBuffer:
    """
    Circular buffer for storing recent frames
    Used for generating pre-event video clips
    """

    def __init__(self,
                 camera_id: str,
                 max_duration_seconds: float = 30.0,
                 target_fps: float = 15.0,
                 max_frames: Optional[int] = None):
        """
        Initialize circular frame buffer

        Args:
            camera_id: Camera identifier
            max_duration_seconds: Maximum duration to buffer
            target_fps: Target frame rate
            max_frames: Maximum frames (overrides duration-based calculation)
        """
        self.camera_id = camera_id
        self.max_duration_seconds = max_duration_seconds
        self.target_fps = target_fps

        # Calculate max frames from duration if not specified
        if max_frames is None:
            max_frames = int(max_duration_seconds * target_fps)

        self.max_frames = max_frames

        # Circular buffer
        self._buffer: deque = deque(maxlen=max_frames)
        self._lock = threading.Lock()

        # Statistics
        self._frame_count = 0
        self._drop_count = 0

        logger.info(f"Frame buffer initialized for {camera_id}: "
                   f"max_frames={max_frames}, duration={max_duration_seconds}s")

    def add_frame(self,
                  frame: np.ndarray,
                  timestamp: Optional[float] = None,
                  frame_id: Optional[int] = None,
                  metadata: Optional[Dict] = None):
        """
        Add a frame to the buffer

        Args:
            frame: Frame data (numpy array)
            timestamp: Frame timestamp (defaults to current time)
            frame_id: Frame identifier
            metadata: Additional frame metadata
        """
        if timestamp is None:
            timestamp = time.time()

        if frame_id is None:
            frame_id = self._frame_count

        self._frame_count += 1

        buffered = BufferedFrame(
            frame=frame.copy(),  # Copy to avoid reference issues
            timestamp=timestamp,
            frame_id=frame_id,
            camera_id=self.camera_id,
            metadata=metadata or {}
        )

        with self._lock:
            self._buffer.append(buffered)

    def get_frames(self,
                   duration_seconds: Optional[float] = None,
                   count: Optional[int] = None,
                   from_timestamp: Optional[float] = None,
                   to_timestamp: Optional[float] = None) -> List[BufferedFrame]:
        """
        Get frames from buffer

        Args:
            duration_seconds: Get last N seconds of frames
            count: Get last N frames
            from_timestamp: Get frames from this timestamp
            to_timestamp: Get frames until this timestamp

        Returns:
            List of buffered frames
        """
        with self._lock:
            frames = list(self._buffer)

        if not frames:
            return []

        # Filter by timestamp range
        if from_timestamp is not None:
            frames = [f for f in frames if f.timestamp >= from_timestamp]

        if to_timestamp is not None:
            frames = [f for f in frames if f.timestamp <= to_timestamp]

        # Filter by duration
        if duration_seconds is not None:
            cutoff = time.time() - duration_seconds
            frames = [f for f in frames if f.timestamp >= cutoff]

        # Limit by count
        if count is not None and len(frames) > count:
            frames = frames[-count:]

        return frames

    def get_clip_frames(self,
                       event_timestamp: float,
                       
                       pre_seconds: float = 5.0,
                       post_seconds: float = 5.0) -> List[BufferedFrame]:
        """
        Get frames for a clip around an event

        Args:
            event_timestamp: Event timestamp
            pre_seconds: Seconds before event
            post_seconds: Seconds after event

        Returns:
            List of frames for the clip
        """
        return self.get_frames(
            from_timestamp=event_timestamp - pre_seconds,
            to_timestamp=event_timestamp + post_seconds
        )

    def get_latest_frame(self) -> Optional[BufferedFrame]:
        """Get the most recent frame"""
        with self._lock:
            if self._buffer:
                return self._buffer[-1]
            return None

    def get_frame_at_timestamp(self, timestamp: float, tolerance: float = 0.1) -> Optional[BufferedFrame]:
        """
        Get frame closest to a specific timestamp

        Args:
            timestamp: Target timestamp
            tolerance: Maximum time difference allowed

        Returns:
            Closest frame or None if none within tolerance
        """
        with self._lock:
            if not self._buffer:
                return None

            closest = min(self._buffer, key=lambda f: abs(f.timestamp - timestamp))
            if abs(closest.timestamp - timestamp) <= tolerance:
                return closest
            return None

    def update_frame_metadata(self, timestamp: float, metadata: Dict[str, Any], tolerance: float = 0.15):
        """
        Merge metadata into the buffered frame closest to the given timestamp.
        Used to attach detection results to frames after async processing.
        """
        with self._lock:
            if not self._buffer:
                return
            closest = min(self._buffer, key=lambda f: abs(f.timestamp - timestamp))
            if abs(closest.timestamp - timestamp) <= tolerance:
                closest.metadata.update(metadata)

    def clear(self):
        """Clear the buffer"""
        with self._lock:
            self._buffer.clear()
        logger.debug(f"Frame buffer cleared for {self.camera_id}")

    def __len__(self) -> int:
        """Get number of frames in buffer"""
        with self._lock:
            return len(self._buffer)

    @property
    def duration_seconds(self) -> float:
        """Get actual duration of buffered content"""
        with self._lock:
            if len(self._buffer) < 2:
                return 0.0
            return self._buffer[-1].timestamp - self._buffer[0].timestamp

    @property
    def oldest_timestamp(self) -> Optional[float]:
        """Get timestamp of oldest frame"""
        with self._lock:
            if self._buffer:
                return self._buffer[0].timestamp
            return None

    @property
    def newest_timestamp(self) -> Optional[float]:
        """Get timestamp of newest frame"""
        with self._lock:
            if self._buffer:
                return self._buffer[-1].timestamp
            return None

    def get_stats(self) -> Dict:
        """Get buffer statistics"""
        with self._lock:
            frame_count = len(self._buffer)
            duration = self.duration_seconds

            return {
                'camera_id': self.camera_id,
                'frame_count': frame_count,
                'max_frames': self.max_frames,
                'fill_ratio': frame_count / self.max_frames if self.max_frames > 0 else 0,
                'duration_seconds': duration,
                'max_duration_seconds': self.max_duration_seconds,
                'oldest_timestamp': self.oldest_timestamp,
                'newest_timestamp': self.newest_timestamp,
                'total_frames_added': self._frame_count,
                'frames_dropped': self._drop_count
            }


class MultiCameraFrameBuffer:
    """
    Manages frame buffers for multiple cameras
    """

    def __init__(self,
                 default_duration_seconds: float = 30.0,
                 default_fps: float = 15.0):
        """
        Initialize multi-camera buffer manager

        Args:
            default_duration_seconds: Default buffer duration
            default_fps: Default target FPS
        """
        self.default_duration_seconds = default_duration_seconds
        self.default_fps = default_fps

        self._buffers: Dict[str, CircularFrameBuffer] = {}
        self._lock = threading.Lock()

        logger.info("Multi-camera frame buffer manager initialized")

    def add_camera(self,
                   camera_id: str,
                   duration_seconds: Optional[float] = None,
                   fps: Optional[float] = None):
        """
        Add a camera buffer

        Args:
            camera_id: Camera identifier
            duration_seconds: Buffer duration (uses default if None)
            fps: Target FPS (uses default if None)
        """
        with self._lock:
            if camera_id in self._buffers:
                logger.warning(f"Camera {camera_id} already has a buffer")
                return

            self._buffers[camera_id] = CircularFrameBuffer(
                camera_id=camera_id,
                max_duration_seconds=duration_seconds or self.default_duration_seconds,
                target_fps=fps or self.default_fps
            )
            logger.info(f"Added buffer for camera {camera_id}")

    def remove_camera(self, camera_id: str):
        """Remove a camera buffer"""
        with self._lock:
            if camera_id in self._buffers:
                del self._buffers[camera_id]
                logger.info(f"Removed buffer for camera {camera_id}")

    def add_frame(self,
                  camera_id: str,
                  frame: np.ndarray,
                  timestamp: Optional[float] = None,
                  frame_id: Optional[int] = None,
                  metadata: Optional[Dict] = None):
        """Add frame to specific camera's buffer"""
        with self._lock:
            buffer = self._buffers.get(camera_id)

        if buffer is None:
            # Auto-create buffer if not exists
            self.add_camera(camera_id)
            with self._lock:
                buffer = self._buffers.get(camera_id)

        if buffer is not None:
            buffer.add_frame(frame, timestamp, frame_id, metadata)

    def update_frame_metadata(self, camera_id: str, timestamp: float, metadata: Dict[str, Any], tolerance: float = 0.15):
        """Merge metadata into the buffered frame closest to the given timestamp for a camera."""
        buffer = self.get_buffer(camera_id)
        if buffer is not None:
            buffer.update_frame_metadata(timestamp, metadata, tolerance)

    def get_buffer(self, camera_id: str) -> Optional[CircularFrameBuffer]:
        """Get buffer for a specific camera"""
        with self._lock:
            return self._buffers.get(camera_id)

    def get_clip_frames(self,
                       camera_id: str,
                       event_timestamp: float,
                       pre_seconds: float = 5.0,
                       post_seconds: float = 5.0) -> List[BufferedFrame]:
        """Get clip frames from specific camera"""
        buffer = self.get_buffer(camera_id)
        if buffer:
            return buffer.get_clip_frames(event_timestamp, pre_seconds, post_seconds)
        return []

    def clear_all(self):
        """Clear all buffers"""
        with self._lock:
            for buffer in self._buffers.values():
                buffer.clear()

    def get_all_stats(self) -> Dict[str, Dict]:
        """Get statistics for all cameras"""
        with self._lock:
            return {
                camera_id: buffer.get_stats()
                for camera_id, buffer in self._buffers.items()
            }
