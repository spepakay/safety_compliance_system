"""
Camera Manager Module
Hot add/remove camera management with RTSP stream handling
"""
import logging
import threading
import time
import queue
from typing import Dict, Optional, List, Callable, Any
from dataclasses import dataclass, field
from enum import Enum
import numpy as np
import cv2

logger = logging.getLogger(__name__)


class CameraState(str, Enum):
    """Camera connection states"""
    DISCONNECTED = 'disconnected'
    CONNECTING = 'connecting'
    CONNECTED = 'connected'
    STREAMING = 'streaming'
    ERROR = 'error'
    STOPPED = 'stopped'


@dataclass
class CameraConfig:
    """Camera configuration"""
    camera_id: str
    rtsp_url: str
    name: str = ''
    location: str = ''
    enabled: bool = True

    # Stream settings
    target_fps: float = 15.0
    resolution: Optional[tuple] = None  # (width, height) or None for native
    buffer_size: int = 2

    # Reconnection settings
    reconnect_delay_seconds: float = 5.0
    max_reconnect_attempts: int = 10

    # Detection settings
    ppe_required: List[str] = field(default_factory=list)
    zones_enabled: List[str] = field(default_factory=list)
    semantic_map_path: Optional[str] = None

    # Calibration
    calibration_path: Optional[str] = None


@dataclass
class CameraStatus:
    """Camera status information"""
    camera_id: str
    state: CameraState
    fps: float = 0.0
    frame_count: int = 0
    error_count: int = 0
    last_frame_time: float = 0.0
    last_error: Optional[str] = None
    reconnect_attempts: int = 0


class CameraStream:
    """
    Individual camera stream handler
    Manages RTSP connection and frame capture
    """

    def __init__(self,
                 config: CameraConfig,
                 frame_callback: Optional[Callable[[str, np.ndarray, float], None]] = None):
        """
        Initialize camera stream

        Args:
            config: Camera configuration
            frame_callback: Callback(camera_id, frame, timestamp) for new frames
        """
        self.config = config
        self.frame_callback = frame_callback

        self.status = CameraStatus(
            camera_id=config.camera_id,
            state=CameraState.DISCONNECTED
        )

        self._cap = None
        self._stop_event = threading.Event()
        self._capture_thread: Optional[threading.Thread] = None
        self._frame_queue: queue.Queue = queue.Queue(maxsize=config.buffer_size)

        # FPS tracking
        self._fps_frames = 0
        self._fps_start_time = time.time()

    def start(self):
        """Start camera stream capture"""
        if self._capture_thread and self._capture_thread.is_alive():
            logger.warning(f"Camera {self.config.camera_id} already running")
            return

        self._stop_event.clear()
        self._capture_thread = threading.Thread(
            target=self._capture_loop,
            daemon=True,
            name=f"camera_{self.config.camera_id}"
        )
        self._capture_thread.start()
        logger.info(f"Camera stream started: {self.config.camera_id}")

    def stop(self):
        """Stop camera stream"""
        self._stop_event.set()
        # Release the capture device FIRST so any blocking cap.read() call
        # fails immediately rather than waiting up to reconnect_delay_seconds.
        self._release_capture()
        if self._capture_thread and self._capture_thread.is_alive():
            self._capture_thread.join(timeout=5.0)
            if self._capture_thread.is_alive():
                logger.warning(f"Camera {self.config.camera_id}: capture thread still alive after stop timeout")
        self.status.state = CameraState.STOPPED
        logger.info(f"Camera stream stopped: {self.config.camera_id}")

    def get_frame(self, timeout: float = 1.0) -> Optional[np.ndarray]:
        """
        Get latest frame from queue

        Args:
            timeout: Timeout in seconds

        Returns:
            Frame or None if no frame available
        """
        try:
            return self._frame_queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def _capture_loop(self):
        """Main capture loop"""
        consecutive_failures = 0
        max_failures_before_log = 10
        frames_logged = 0
        last_log_time = time.time()

        while not self._stop_event.is_set():
            try:
                # Connect if needed — bail out immediately if stop was requested
                if self._cap is None or not self._cap.isOpened():
                    if not self._connect():
                        # Wait for reconnect delay, but wake immediately on stop
                        if self._stop_event.wait(timeout=self.config.reconnect_delay_seconds):
                            break
                        continue

                # Check stop again before blocking in cap.read()
                if self._stop_event.is_set():
                    break

                # Capture frame
                read_start = time.time()
                ret, frame = self._cap.read()
                read_time = time.time() - read_start

                if self.status.frame_count < 5:
                    logger.debug(f"[CAPTURE] Camera {self.config.camera_id}: Frame read took {read_time*1000:.2f}ms, ret={ret}")

                if not ret or frame is None:
                    # Local file: seek back to frame 0 to loop instead of reconnecting
                    if self._cap is not None and self._is_local_file(self.config.rtsp_url):
                        logger.info(f"Camera {self.config.camera_id}: End of file reached, looping back to start")
                        self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        continue

                    consecutive_failures += 1
                    self.status.error_count += 1
                    self.status.last_error = "Failed to read frame"

                    if consecutive_failures >= max_failures_before_log:
                        logger.warning(f"Camera {self.config.camera_id}: Failed to read frame "
                                       f"({consecutive_failures} consecutive failures). "
                                       f"Stream URL: {self.config.rtsp_url}.")
                        consecutive_failures = 0

                    self._release_capture()
                    # Short interruptible wait before reconnect attempt
                    if self._stop_event.wait(timeout=0.1):
                        break
                    continue

                # Success
                consecutive_failures = 0
                timestamp = time.time()

                frames_logged += 1
                if frames_logged <= 5 or (time.time() - last_log_time) >= 5.0:
                    logger.info(f"Camera {self.config.camera_id}: Frame captured successfully "
                                f"(frame #{self.status.frame_count + 1}, shape: {frame.shape})")
                    last_log_time = time.time()

                if self.config.resolution:
                    frame = self._resize_frame(frame)

                self.status.frame_count += 1
                self.status.last_frame_time = timestamp
                self.status.state = CameraState.STREAMING
                self._update_fps()

                # Add to queue (drop oldest if full)
                try:
                    self._frame_queue.put_nowait(frame)
                except queue.Full:
                    try:
                        self._frame_queue.get_nowait()
                        self._frame_queue.put_nowait(frame)
                    except Exception:
                        pass

                # Deliver frame to callback — check stop first
                if self._stop_event.is_set():
                    break

                if self.frame_callback:
                    try:
                        if self.status.frame_count <= 5 or self.status.frame_count % 50 == 0:
                            logger.info(f"[CAPTURE] Camera {self.config.camera_id}: Calling frame callback for frame #{self.status.frame_count}")
                        self.frame_callback(self.config.camera_id, frame, timestamp)
                    except Exception as e:
                        logger.error(f"[CAPTURE] Frame callback error for {self.config.camera_id}: {e}", exc_info=True)

                # FPS throttle — interruptible so stop is noticed quickly
                if self.config.target_fps > 0:
                    frame_time = 1.0 / self.config.target_fps
                    elapsed = time.time() - timestamp
                    remaining = frame_time - elapsed
                    if remaining > 0:
                        self._stop_event.wait(timeout=remaining)

            except Exception as e:
                self.status.error_count += 1
                self.status.last_error = str(e)
                self.status.state = CameraState.ERROR
                logger.error(f"Camera {self.config.camera_id} error: {e}", exc_info=True)
                self._release_capture()
                if self._stop_event.wait(timeout=self.config.reconnect_delay_seconds):
                    break

        logger.info(f"Camera {self.config.camera_id}: capture loop exited")

    @staticmethod
    def _is_local_file(url: str) -> bool:
        """Return True if the source is a local file rather than a network stream."""
        lowered = url.lower()
        return not any(lowered.startswith(prefix) for prefix in ("rtsp://", "rtsps://", "rtmp://", "http://", "https://"))

    def _connect(self) -> bool:
        """Connect to camera"""
        # Bail immediately if stop has been requested
        if self._stop_event.is_set():
            return False

        try:
            import cv2
        except ImportError:
            logger.error("OpenCV not available")
            return False

        self.status.state = CameraState.CONNECTING
        self.status.reconnect_attempts += 1

        # Local files don't need reconnection — treat exhausted attempts as fatal only for streams.
        if self.status.reconnect_attempts > self.config.max_reconnect_attempts and not self._is_local_file(self.config.rtsp_url):
            self.status.state = CameraState.ERROR
            self.status.last_error = "Max reconnection attempts exceeded"
            logger.error(f"Camera {self.config.camera_id}: Max reconnection attempts exceeded")
            return False

        logger.info(f"Connecting to camera {self.config.camera_id}: {self.config.rtsp_url}")

        try:
            self._cap = cv2.VideoCapture(self.config.rtsp_url, cv2.CAP_FFMPEG)

            # Set buffer size
            self._cap.set(cv2.CAP_PROP_BUFFERSIZE, self.config.buffer_size)

            if self._cap.isOpened():
                self.status.state = CameraState.CONNECTED
                self.status.reconnect_attempts = 0
                logger.info(f"Camera {self.config.camera_id} connected")

                # Test read immediately to verify stream is working
                test_ret, test_frame = self._cap.read()
                if test_ret and test_frame is not None:
                    logger.info(f"Camera {self.config.camera_id}: Successfully read test frame "
                              f"(shape: {test_frame.shape}, dtype: {test_frame.dtype})")
                else:
                    logger.warning(f"Camera {self.config.camera_id}: Connected but cannot read frames. "
                                  f"Stream may not be ready yet. ret={test_ret}, frame={test_frame is not None}")

                return True
            else:
                self.status.last_error = "Failed to open stream"
                logger.error(f"Camera {self.config.camera_id}: Failed to open stream: {self.config.rtsp_url}")
                return False

        except Exception as e:
            self.status.last_error = str(e)
            logger.error(f"Failed to connect to camera {self.config.camera_id}: {e}")
            return False

    def _release_capture(self):
        """Release capture device"""
        if self._cap:
            self._cap.release()
            self._cap = None

    def _resize_frame(self, frame: np.ndarray) -> np.ndarray:
        """Resize frame to target resolution"""
        try:
            import cv2
            return cv2.resize(frame, self.config.resolution)
        except:
            return frame

    def _update_fps(self):
        """Update FPS calculation"""
        self._fps_frames += 1
        elapsed = time.time() - self._fps_start_time

        if elapsed >= 1.0:
            self.status.fps = self._fps_frames / elapsed
            self._fps_frames = 0
            self._fps_start_time = time.time()


class CameraManager:
    """
    Manages multiple camera streams with hot add/remove support
    """

    def __init__(self,
                 frame_callback: Optional[Callable[[str, np.ndarray, float], None]] = None,
                 max_cameras: int = 16):
        """
        Initialize camera manager

        Args:
            frame_callback: Global callback for all camera frames
            max_cameras: Maximum number of cameras to manage
        """
        self.frame_callback = frame_callback
        self.max_cameras = max_cameras

        self._cameras: Dict[str, CameraStream] = {}
        self._configs: Dict[str, CameraConfig] = {}
        self._lock = threading.Lock()

        logger.info(f"Camera manager initialized (max_cameras={max_cameras})")

    def add_camera(self, config: CameraConfig, start: bool = True) -> bool:
        """
        Add a camera

        Args:
            config: Camera configuration
            start: Whether to start streaming immediately

        Returns:
            True if camera was added
        """
        with self._lock:
            if len(self._cameras) >= self.max_cameras:
                logger.error(f"Maximum cameras ({self.max_cameras}) reached")
                return False

            if config.camera_id in self._cameras:
                logger.warning(f"Camera {config.camera_id} already exists")
                return False

            stream = CameraStream(config, frame_callback=self.frame_callback)
            self._cameras[config.camera_id] = stream
            self._configs[config.camera_id] = config

            if start and config.enabled:
                stream.start()

            logger.info(f"Camera added: {config.camera_id}")
            return True

    def remove_camera(self, camera_id: str) -> bool:
        """
        Remove a camera

        Args:
            camera_id: Camera identifier

        Returns:
            True if camera was removed
        """
        with self._lock:
            if camera_id not in self._cameras:
                logger.warning(f"Camera {camera_id} not found")
                return False

            stream = self._cameras[camera_id]
            stream.stop()

            del self._cameras[camera_id]
            del self._configs[camera_id]

            logger.info(f"Camera removed: {camera_id}")
            return True

    def start_camera(self, camera_id: str) -> bool:
        """Start a specific camera"""
        with self._lock:
            if camera_id not in self._cameras:
                return False
            self._cameras[camera_id].start()
            return True

    def stop_camera(self, camera_id: str) -> bool:
        """Stop a specific camera"""
        with self._lock:
            if camera_id not in self._cameras:
                return False
            self._cameras[camera_id].stop()
            return True

    def start_all(self):
        """Start all enabled cameras"""
        with self._lock:
            for camera_id, stream in self._cameras.items():
                config = self._configs[camera_id]
                if config.enabled:
                    stream.start()

    def stop_all(self):
        """Stop all cameras"""
        with self._lock:
            for stream in self._cameras.values():
                stream.stop()

    def get_camera(self, camera_id: str) -> Optional[CameraStream]:
        """Get camera stream by ID"""
        with self._lock:
            return self._cameras.get(camera_id)

    def get_config(self, camera_id: str) -> Optional[CameraConfig]:
        """Get camera config by ID (thread-safe, non-blocking with timeout)"""
        # Use timeout to avoid blocking if lock is held by another thread
        lock_acquired = self._lock.acquire(timeout=0.1)  # 100ms timeout
        if not lock_acquired:
            logger.warning(f"get_config timeout for {camera_id} - lock not acquired within 100ms, returning None")
            return None
        try:
            return self._configs.get(camera_id)
        finally:
            self._lock.release()

    def update_config(self, config: CameraConfig) -> bool:
        """Update camera configuration"""
        with self._lock:
            if config.camera_id not in self._cameras:
                return False

            old_config = self._configs[config.camera_id]
            stream = self._cameras[config.camera_id]

            # Check if restart is needed
            restart_needed = (
                old_config.rtsp_url != config.rtsp_url or
                old_config.resolution != config.resolution
            )

            self._configs[config.camera_id] = config
            stream.config = config

            if restart_needed:
                stream.stop()
                if config.enabled:
                    stream.start()

            return True

    def get_frame(self, camera_id: str, timeout: float = 1.0) -> Optional[np.ndarray]:
        """Get latest frame from a camera"""
        stream = self.get_camera(camera_id)
        if stream:
            return stream.get_frame(timeout)
        return None

    def get_all_status(self) -> Dict[str, CameraStatus]:
        """Get status of all cameras"""
        with self._lock:
            return {
                camera_id: stream.status
                for camera_id, stream in self._cameras.items()
            }

    def get_camera_ids(self) -> List[str]:
        """Get list of camera IDs"""
        with self._lock:
            return list(self._cameras.keys())

    def get_active_camera_count(self) -> int:
        """Get count of actively streaming cameras"""
        with self._lock:
            return sum(
                1 for stream in self._cameras.values()
                if stream.status.state == CameraState.STREAMING
            )

    def get_stats(self) -> Dict:
        """Get manager statistics"""
        with self._lock:
            total_fps = sum(s.status.fps for s in self._cameras.values())
            total_frames = sum(s.status.frame_count for s in self._cameras.values())
            total_errors = sum(s.status.error_count for s in self._cameras.values())
            # Calculate active cameras directly (don't call get_active_camera_count to avoid deadlock)
            active_cameras = sum(
                1 for stream in self._cameras.values()
                if stream.status.state == CameraState.STREAMING
            )

            return {
                'total_cameras': len(self._cameras),
                'max_cameras': self.max_cameras,
                'active_cameras': active_cameras,
                'total_fps': total_fps,
                'total_frames': total_frames,
                'total_errors': total_errors,
                'cameras': {
                    cid: {
                        'state': s.status.state.value,
                        'fps': s.status.fps,
                        'frames': s.status.frame_count,
                        'errors': s.status.error_count
                    }
                    for cid, s in self._cameras.items()
                }
            }

    def to_dict(self) -> Dict:
        """Export configuration to dictionary"""
        with self._lock:
            return {
                'max_cameras': self.max_cameras,
                'cameras': {
                    cid: {
                        'camera_id': c.camera_id,
                        'rtsp_url': c.rtsp_url,
                        'name': c.name,
                        'location': c.location,
                        'enabled': c.enabled,
                        'target_fps': c.target_fps,
                        'resolution': c.resolution,
                        'ppe_required': c.ppe_required,
                        'zones_enabled': c.zones_enabled
                    }
                    for cid, c in self._configs.items()
                }
            }

    @classmethod
    def from_dict(cls,
                  data: Dict,
                  frame_callback: Optional[Callable] = None) -> 'CameraManager':
        """Create camera manager from dictionary"""
        manager = cls(
            frame_callback=frame_callback,
            max_cameras=data.get('max_cameras', 16)
        )

        for cid, cdata in data.get('cameras', {}).items():
            config = CameraConfig(
                camera_id=cdata['camera_id'],
                rtsp_url=cdata['rtsp_url'],
                name=cdata.get('name', ''),
                location=cdata.get('location', ''),
                enabled=cdata.get('enabled', True),
                target_fps=cdata.get('target_fps', 15.0),
                resolution=tuple(cdata['resolution']) if cdata.get('resolution') else None,
                ppe_required=cdata.get('ppe_required', []),
                zones_enabled=cdata.get('zones_enabled', [])
            )
            manager.add_camera(config, start=False)

        return manager
